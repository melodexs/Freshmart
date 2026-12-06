"""The order screens: the cancellation dialog is ours, and the confirmation keeps two numbers apart."""

from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "web"


def test_the_confirmation_page_ships_two_separate_sections(client):
    html = client.get("/").text
    assert 'id="payCard"' in html and 'id="refValue"' in html
    assert 'id="copyAccount"' in html and 'id="copyRef"' in html
    assert "Payment details" in html and "Your order reference" in html
    assert "/static/js/confirm-panel.js" in html


def test_the_panel_script_is_served(client):
    r = client.get("/static/js/confirm-panel.js")
    assert r.status_code == 200
    assert "freshmartConfirmPanel" in r.text


def test_the_admin_page_loads_the_dialog_script(client):
    html = client.get("/admin").text
    assert "/static/admin/dialog.js" in html
    assert client.get("/static/admin/dialog.js").status_code == 200


def test_order_cancellation_no_longer_uses_a_native_confirm():
    source = (WEB / "static" / "admin" / "admin.js").read_text()
    assert "window.confirm(`Cancel order" not in source
    assert "confirm(`Cancel order" not in source
    assert "freshmartDialog.confirm({" in source
    # The dialog is opened before any request, so choosing Keep order can never cancel anything.
    cancel_block = source[source.index("freshmartDialog.confirm({") :]
    assert cancel_block.index("freshmartDialog.confirm({") < cancel_block.index(
        "await api(`/orders/"
    )


# ---------- the customer cancellation dialog ----------


def test_customer_order_cards_no_longer_use_a_native_confirm():
    source = (WEB.parent / "api" / "app" / "templates" / "partials" / "orders.html").read_text()
    assert "hx-confirm" not in source
    assert "confirm(" not in source
    # The button still exists, but now hands the decision to the Freshmart dialog.
    assert "data-fm-cancel" in source
    assert "data-order-id" in source
    assert "data-order-total" in source
    assert "data-order-refund" in source


def test_the_cancel_dialog_is_referenced_and_served(client):
    html = client.get("/").text
    assert 'id="cancelOrderOverlay"' in html
    assert "Keep order" in html and "Confirm cancellation" in html
    assert "/static/js/cancel-order.js" in html
    assert "/static/cancel-dialog.css" in html
    script = client.get("/static/js/cancel-order.js")
    assert script.status_code == 200 and "freshmartCancelDialog" in script.text
    assert client.get("/static/cancel-dialog.css").status_code == 200


def test_the_cancel_dialog_never_submits_on_its_own(client):
    """The dialog is markup plus a handler: no hx-post, no form, nothing that fires on load."""
    html = client.get("/").text
    dialog = html[html.index('id="cancelOrderOverlay"') :]
    dialog = dialog[: dialog.index("</div>\n</div>") + 12]
    assert "hx-post" not in dialog
    assert "hx-confirm" not in dialog
    assert "<form" not in dialog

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

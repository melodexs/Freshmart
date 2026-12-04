"""New-order notifications: what is sent, when, and what happens when it cannot be sent."""

from __future__ import annotations

import asyncio

import pytest

SIGNUP = {
    "name": "Ada Obi",
    "phone": "08011111111",
    "email": "ada@example.com",
    "password": "secret123",
    "passwordConfirm": "secret123",
}
ORDER = {
    "items": [{"productId": "p1", "optionIndex": 1, "qty": 2}],
    "name": "Ada Obi",
    "address": "12 Market Rd",
    "phone": "08022222222",
    "city": "Otukpo",
    "payMethod": "delivery",
}


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


@pytest.fixture
def sent(monkeypatch):
    """Capture provider payloads instead of calling out, and configure both channels."""
    from app import mailer, whatsapp

    box = {"email": [], "whatsapp": []}

    def email_post(payload):
        box["email"].append(payload)
        return True

    def whatsapp_post(payload):
        box["whatsapp"].append(payload)
        return True

    monkeypatch.setattr(mailer, "_post", email_post)
    monkeypatch.setattr(whatsapp, "_post", whatsapp_post)
    for key, value in {
        "RESEND_API_KEY": "test-key",
        "EMAIL_FROM": "shop@example.com",
        "PUBLIC_URL": "https://example.test",
        "MANAGER_EMAIL": "manager@example.test",
        "WHATSAPP_TOKEN": "test-token",
        "WHATSAPP_PHONE_NUMBER_ID": "1234567890",
        "WHATSAPP_MANAGER_NUMBER": "2348030000000",
        "WHATSAPP_TEMPLATE_NAME": "new_order",
    }.items():
        monkeypatch.setenv(key, value)
    return box


def place(client, **over):
    client.post("/api/auth/signup", json=SIGNUP)
    return client.post("/api/orders", json={**ORDER, **over})


def test_a_placed_order_emails_the_manager_with_the_stored_facts(client, sent):
    r = place(client)
    assert r.status_code == 200
    order = r.json()["order"]
    assert len(sent["email"]) == 1
    mail = sent["email"][0]
    assert mail["to"] == ["manager@example.test"]
    body = mail["text"]
    for expected in (
        order["id"],
        "Ada Obi",
        "08022222222",
        "12 Market Rd",
        "Otukpo",
        "2 x Local Rice (5 cups)",  # name and quantity as stored
        "NGN 3,800",
        "NGN 0",  # free delivery under the threshold
        "Pay on Delivery",
        "Awaiting delivery",
        "https://example.test/admin",
    ):
        assert expected in body, expected
    assert order["id"] in mail["subject"]


def test_whatsapp_uses_the_approved_template_and_server_data(client, sent):
    order = place(client).json()["order"]
    assert len(sent["whatsapp"]) == 1
    msg = sent["whatsapp"][0]
    assert msg["to"] == "2348030000000"
    assert msg["template"]["name"] == "new_order"
    params = [p["text"] for p in msg["template"]["components"][0]["parameters"]]
    assert params[0] == order["id"]
    assert "Ada Obi" in params[1] and "08022222222" in params[1]
    assert params[2] == "NGN 3,800"
    assert params[3] == "Pay on Delivery"
    assert params[4] == "Otukpo"
    assert params[5] == order["status"]
    assert params[6].endswith("/admin")


def test_the_message_is_priced_by_the_server_not_the_request(client, sent):
    order = place(client, total=1, subtotal=1, deliveryFee=0).json()["order"]
    assert order["total"] == 3800
    assert "NGN 3,800" in sent["email"][0]["text"]
    assert "Total: NGN 3,800" in sent["email"][0]["text"]
    assert "Total: NGN 1" not in sent["email"][0]["text"]


def test_a_broken_provider_never_breaks_the_order(client, monkeypatch):
    from app import mailer, whatsapp

    def boom(payload):
        raise RuntimeError("provider down")

    monkeypatch.setattr(mailer, "_post", boom)
    monkeypatch.setattr(whatsapp, "_post", boom)
    monkeypatch.setenv("RESEND_API_KEY", "test-key")
    monkeypatch.setenv("EMAIL_FROM", "shop@example.com")
    monkeypatch.setenv("PUBLIC_URL", "https://example.test")
    monkeypatch.setenv("MANAGER_EMAIL", "manager@example.test")
    r = place(client)
    assert r.status_code == 200, r.text
    order = r.json()["order"]
    assert order["status"].startswith("Awaiting delivery")
    from app import db

    fresh = run(db.get_order(order["id"]))
    assert fresh is not None, "the order is still saved"


def test_one_order_event_notifies_once(client, sent):
    from app import db, notifications

    order = place(client).json()["order"]
    assert len(sent["email"]) == 1
    again = run(notifications.order_placed(order))
    assert again["sent"] is False and again["reason"] == "already notified"
    assert len(sent["email"]) == 1
    assert len(sent["whatsapp"]) == 1
    detail = run(db.get_order(order["id"]))["paymentDetail"]["notified"]
    assert detail["email"] == "sent" and detail["whatsapp"] == "sent"


def test_status_changes_do_not_send_another_message(client, sent, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-secret-key")
    order = place(client).json()["order"]
    assert len(sent["email"]) == 1
    r = client.post(
        f"/api/store/admin/orders/{order['id']}/status",
        json={"status": "Preparing your order"},
        headers={"X-Staff-Key": "staff-secret-key"},
    )
    assert r.status_code == 200, r.text
    assert len(sent["email"]) == 1, "a status move is not a new order"


def test_unconfigured_channels_say_so_plainly(client, monkeypatch):
    from app import notifications, whatsapp

    for key in (
        "RESEND_API_KEY",
        "EMAIL_FROM",
        "PUBLIC_URL",
        "MANAGER_EMAIL",
        "WHATSAPP_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "WHATSAPP_MANAGER_NUMBER",
        "WHATSAPP_TEMPLATE_NAME",
    ):
        monkeypatch.delenv(key, raising=False)
    state = notifications.status()
    assert state["email"]["ready"] is False and state["email"]["reason"]
    assert state["whatsapp"]["ready"] is False and state["whatsapp"]["reason"]
    assert whatsapp.send_new_order.__name__ == "send_new_order"
    assert run(whatsapp.send_new_order({})) == "off"


def test_a_bad_manager_number_is_reported_not_guessed(monkeypatch):
    from app import whatsapp

    monkeypatch.setenv("WHATSAPP_TOKEN", "t")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "1")
    monkeypatch.setenv("WHATSAPP_TEMPLATE_NAME", "new_order")
    monkeypatch.setenv("WHATSAPP_MANAGER_NUMBER", "0803 000 0000")
    assert whatsapp.configured() is False
    assert "manager" in whatsapp.not_configured_reason().lower()


def test_the_admin_dashboard_reports_the_real_channel_state(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-secret-key")
    r = client.get("/api/store/admin/alerts", headers={"X-Staff-Key": "staff-secret-key"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["channels"]["dashboard"] is True
    assert isinstance(body["channels"]["whatsapp"], bool)
    assert set(body["channelSetup"]) == {"email", "whatsapp"}

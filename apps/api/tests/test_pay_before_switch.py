"""Pay Before Delivery: the owner can stop offering Monnify accounts without touching the gateway.

With the switch off, a new pay-before order is a plain manual bank transfer: no account is
minted, the customer is shown the store's bank details, and the order waits for a human to
confirm the money. The gateway stays configured, so webhooks and old orders keep working.
"""

from __future__ import annotations

import asyncio

import pytest

STAFF = {"X-Staff-Key": "staff-secret-key"}
SIGNUP = {
    "name": "Ada",
    "phone": "08011111111",
    "email": "ada@example.com",
    "password": "secret123",
    "passwordConfirm": "secret123",
}
BANK = {"bank": "PalmPay", "accountName": "Test Owner", "accountNumber": "0123456789"}


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def order(client, pay="before"):
    return client.post(
        "/api/orders",
        json={
            "items": [{"productId": "p1", "optionIndex": 0, "qty": 1}],
            "name": "Ada Obi",
            "address": "12 Market Rd",
            "phone": "08022222222",
            "city": "Otukpo",
            "payMethod": pay,
        },
    )


@pytest.fixture
def shop(client, monkeypatch):
    """A store with a manual account, a configured gateway and staff access."""
    from app import config, db, monnify, payments

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-secret-key")
    monkeypatch.setattr(config, "MONNIFY_READY", True)
    monkeypatch.setattr(config, "MONNIFY_IS_SANDBOX", True)
    run(db.set_setting("bank_details", {"accounts": [BANK]}))
    client.post("/api/auth/signup", json=SIGNUP)

    calls = {"attach": 0}

    async def fake_attach(o, force_new=False):
        calls["attach"] += 1
        return {"accountNumber": "9000000001"}

    monkeypatch.setattr(payments, "attach_account", fake_attach)
    return client, calls, monnify


def test_monnify_is_used_while_it_is_still_offered(shop):
    client, calls, _ = shop
    r = order(client)
    assert r.status_code == 200
    assert calls["attach"] == 1, "a pay-before order should still be given a gateway account"


def test_switching_monnify_off_makes_pay_before_a_manual_transfer(shop):
    client, calls, _ = shop
    assert (
        client.put(
            "/api/store/admin/settings", json={"monnifyOffered": False}, headers=STAFF
        ).status_code
        == 200
    )
    r = order(client)
    assert r.status_code == 200
    body = r.json()
    assert calls["attach"] == 0, "no gateway account may be minted once the offer is off"
    assert body["payment"] is None
    assert "monnify" not in (body["order"].get("paymentDetail") or {})
    assert body["order"]["status"].startswith("Awaiting payment")


def test_the_manual_account_is_what_the_customer_is_told_to_pay(shop):
    client, _, _ = shop
    client.put("/api/store/admin/settings", json={"monnifyOffered": False}, headers=STAFF)
    import re

    home = client.get("/").text
    cfg = re.search(r'<script id="app-config" type="application/json">(.*?)</script>', home, re.S)
    import json

    parsed = json.loads(cfg.group(1))
    assert parsed["monnifyReady"] is False
    assert parsed["bank"]["ready"] is True
    assert parsed["bank"]["accounts"][0]["bank"] == "PalmPay"
    assert parsed["bank"]["accounts"][0]["accountNumber"] == "0123456789"


def test_the_page_advertises_monnify_while_it_is_offered(shop):
    client, _, _ = shop
    import json
    import re

    home = client.get("/").text
    cfg = re.search(r'<script id="app-config" type="application/json">(.*?)</script>', home, re.S)
    assert json.loads(cfg.group(1))["monnifyReady"] is True


def test_a_switched_off_gateway_still_confirms_old_orders(shop):
    client, _, _ = shop
    client.put("/api/store/admin/settings", json={"monnifyOffered": False}, headers=STAFF)
    from app import payments

    code, _ = run(payments.handle_webhook(b"{}", None))
    assert code != 503, "turning the offer off must not stop webhooks for existing orders"


def test_pay_on_delivery_is_untouched(shop):
    client, calls, _ = shop
    client.put("/api/store/admin/settings", json={"monnifyOffered": False}, headers=STAFF)
    r = order(client, pay="delivery")
    assert r.status_code == 200
    assert r.json()["order"]["status"].startswith("Awaiting delivery")
    assert calls["attach"] == 0


def test_the_switch_is_readable_and_validated(shop):
    client, _, _ = shop
    assert client.get("/api/store/admin/settings", headers=STAFF).json()["monnifyOffered"] is True
    client.put("/api/store/admin/settings", json={"monnifyOffered": False}, headers=STAFF)
    assert client.get("/api/store/admin/settings", headers=STAFF).json()["monnifyOffered"] is False
    bad = client.put("/api/store/admin/settings", json={"monnifyOffered": "yes"}, headers=STAFF)
    assert bad.status_code == 400

"""Checkout must fail honestly when the signed-in account is gone, and never lose stock to it.

The production failure this covers: a customer's cookie was still valid, but the customer row no
longer existed in the database the app was pointed at, so the order insert hit
`orders_user_email_fkey` and the customer got "Something went wrong. Please try again." while
stock stayed reserved for an order that was never saved.
"""

from __future__ import annotations

import asyncio

import pytest

SIGNUP = {
    "name": "Ada",
    "phone": "08011111111",
    "email": "ada@example.com",
    "password": "secret123",
    "passwordConfirm": "secret123",
}
LOST = "no longer available"


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def place(client, **over):
    body = {
        "items": [{"productId": "p1", "optionIndex": 0, "qty": 2}],
        "name": "Ada Obi",
        "address": "12 Market Rd",
        "phone": "08022222222",
        "city": "Otukpo",
        "payMethod": "delivery",
        **over,
    }
    return client.post("/api/orders", json=body)


@pytest.fixture
def shop(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-secret-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    assert client.post("/api/auth/signup", json=SIGNUP).status_code == 200
    return client


def stock_of(product_id="p1"):
    from app import db

    return run(db.get_product(product_id))["stock"]


def test_a_session_whose_account_is_gone_asks_the_customer_to_sign_in(shop, monkeypatch):
    from app import db

    before = stock_of()

    async def missing(_email):
        return None

    monkeypatch.setattr(db, "get_user_by_email", missing)

    r = place(shop)
    assert r.status_code == 401, r.text
    assert LOST in r.json()["error"]
    assert run(db.get_orders_for_user(SIGNUP["email"])) == []
    assert stock_of() == before, "nothing may be reserved for an order that cannot be saved"


def test_a_foreign_key_refusal_is_reported_as_a_lost_account_and_stock_returns(shop, monkeypatch):
    from app import db

    class ForeignKeyViolationError(Exception):
        """What asyncpg raises when orders.user_email has no matching users row."""

    async def refuse(_order):
        raise ForeignKeyViolationError(
            'insert or update on table "orders" violates foreign key constraint '
            '"orders_user_email_fkey"'
        )

    before = stock_of()
    monkeypatch.setattr(db, "add_order", refuse)

    r = place(shop)
    assert r.status_code == 401, r.text
    assert LOST in r.json()["error"]
    assert stock_of() == before, "the reservation must be given back"


def test_a_real_database_failure_is_still_a_server_error(shop, monkeypatch):
    from app import db

    async def boom(_order):
        raise RuntimeError("connection closed")

    before = stock_of()
    monkeypatch.setattr(db, "add_order", boom)

    # An unexpected fault is not swallowed: the app's error handler turns it into the generic
    # 500 message (covered in test_api), and the reservation is still given back.
    with pytest.raises(RuntimeError):
        place(shop)
    assert stock_of() == before


def test_a_discount_is_released_when_the_order_cannot_be_saved(shop, monkeypatch):
    from app import db

    class ForeignKeyViolationError(Exception):
        pass

    async def seed():
        await db.save_discount(
            {
                "code": "SAVE10",
                "kind": "percent",
                "value": 10,
                "minSubtotal": 0,
                "maxUses": 5,
                "perCustomer": 1,
                "active": True,
            }
        )

    run(seed())
    claimed = []

    async def refuse(_order):
        raise ForeignKeyViolationError("orders_user_email_fkey")

    real_claim = db.claim_discount

    async def spy(code_rule, email, order_id, amount):
        ok = await real_claim(code_rule, email, order_id, amount)
        if ok:
            claimed.append(order_id)
        return ok

    monkeypatch.setattr(db, "add_order", refuse)
    monkeypatch.setattr(db, "claim_discount", spy)

    r = place(shop, discountCode="SAVE10")
    assert r.status_code == 401, r.text
    assert claimed, "the code was claimed before the insert"
    used, mine = run(db.discount_usage("SAVE10", SIGNUP["email"]))
    assert (used, mine) == (0, False), "a failed order must not burn the customer's code"


def test_the_storefront_reports_whether_the_gateway_is_ready(shop):
    body = shop.get("/api/products").json()
    assert body["monnifyReady"] is False, "no gateway credentials are configured in tests"
    assert "bank" in body and "areas" in body


def test_pay_before_is_refused_while_neither_a_gateway_nor_a_bank_account_is_ready(shop):
    from app import db

    run(db.set_setting("bank_details", {}))  # the store has published no account
    r = place(shop, payMethod="before")
    assert r.status_code == 409
    assert "not available right now" in r.json()["error"]


def test_pay_before_still_works_from_the_stores_own_bank_account(shop):
    """The PalmPay path: no gateway, but published bank details. The order is saved unpaid."""
    from app import db

    run(
        db.set_setting(
            "bank_details",
            {
                "bank": "PalmPay",
                "accountName": "Okwudiri Christian Onwe",
                "accountNumber": "8130055678",
            },
        )
    )
    r = place(shop, payMethod="before")
    assert r.status_code == 200, r.text
    order = r.json()["order"]
    assert order["payMethod"] == "before"
    from app.order_status import INITIAL

    assert order["status"] == INITIAL["before"]
    assert r.json()["payment"] is None, "no gateway account is minted when the gateway is off"
    assert order["total"] == order["subtotal"] + order["deliveryFee"] - order["discount"]

"""Delivery is free while the goods subtotal is at or below the threshold.

The rule is strict: a basket of exactly the threshold is delivered free, and the area fee starts
at one naira above it. The threshold looks at the goods only, never at the final total, and the
server prices it from its own catalogue rather than from anything the browser sends.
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

# p1 options: 0 = 1 cup (400), 1 = 5 cups (1,900), 2 = 10 cups (3,700), 3 = 20 cups (7,200).
EXACTLY_15_000 = [
    {"productId": "p1", "optionIndex": 3, "qty": 1},  # 7,200
    {"productId": "p1", "optionIndex": 2, "qty": 2},  # 7,400
    {"productId": "p1", "optionIndex": 0, "qty": 1},  # 400
]
ABOVE_15_000 = [
    {"productId": "p1", "optionIndex": 3, "qty": 1},  # 7,200
    {"productId": "p1", "optionIndex": 2, "qty": 2},  # 7,400
    {"productId": "p1", "optionIndex": 0, "qty": 2},  # 800
]
WELL_ABOVE = [{"productId": "p1", "optionIndex": 3, "qty": 3}]  # 21,600


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def order(client, items, **over):
    body = {
        "items": items,
        "name": "Ada Obi",
        "address": "12 Market Rd",
        "phone": "08022222222",
        "city": "Otukpo",
        "payMethod": "delivery",
        **over,
    }
    return client.post("/api/orders", json=body)


@pytest.fixture
def shop(client):
    client.post("/api/auth/signup", json=SIGNUP)
    return client


@pytest.mark.parametrize(
    ("area_fee", "subtotal", "expected"),
    [
        (800, 0, 0),
        (800, 5_000, 0),
        (800, 10_000, 0),
        (800, 14_999, 0),
        (800, 15_000, 0),  # exactly the threshold is still free
        (800, 15_001, 800),  # strictly above it pays the fee
        (800, 18_000, 800),
        (800, 20_000, 800),
        (800, 30_000, 800),
        (1_500, 15_001, 1_500),  # the configured area fee, not a new amount
        (0, 30_000, 0),  # a free area stays free above the threshold
    ],
)
def test_the_fee_boundary_is_strict(area_fee, subtotal, expected):
    from app import catalogue

    assert catalogue.fee_for_subtotal(area_fee, subtotal) == expected


def test_a_basket_of_exactly_the_threshold_is_delivered_free(shop):
    o = order(shop, EXACTLY_15_000).json()["order"]
    assert o["subtotal"] == 15_000
    assert o["deliveryFee"] == 0
    assert o["total"] == 15_000


def test_a_basket_above_the_threshold_pays_the_area_fee(shop):
    o = order(shop, ABOVE_15_000).json()["order"]
    assert o["subtotal"] == 15_400
    assert o["deliveryFee"] == 800
    assert o["total"] == 15_400 + 800


def test_the_configured_area_fee_applies_above_the_threshold(shop):
    from app import db

    run(db.set_setting("delivery_areas", [{"name": "Otukpo", "fee": 1_500}]))
    o = order(shop, WELL_ABOVE).json()["order"]
    assert o["subtotal"] == 21_600 and o["deliveryFee"] == 1_500
    assert o["total"] == 21_600 + 1_500


def test_the_threshold_ignores_the_discount_and_the_final_total(shop):
    """A code takes money off the goods, but it cannot buy free delivery by shrinking the total."""
    from app import db

    run(
        db.save_discount(
            {
                "code": "SAVE10",
                "kind": "percent",
                "value": 10,
                "active": True,
                "minSubtotal": 0,
                "maxUses": 0,
                "used": 0,
                "uses": [],
            }
        )
    )
    o = order(shop, ABOVE_15_000, discountCode="SAVE10").json()["order"]
    assert o["subtotal"] == 15_400
    assert o["discount"] == 1_540
    assert o["deliveryFee"] == 800, "the threshold looks at the goods, not at the discounted total"
    assert o["total"] == 15_400 - 1_540 + 800


def test_the_browser_cannot_lower_the_subtotal_to_earn_free_delivery(shop):
    o = order(
        shop,
        WELL_ABOVE,
        subtotal=1,
        total=1,
        deliveryFee=0,
        items_total=1,
    ).json()["order"]
    assert o["subtotal"] == 21_600
    assert o["deliveryFee"] == 800
    assert o["total"] == 21_600 + 800


def test_the_pages_publish_the_threshold_to_the_browser(shop):
    """The cart preview uses the server's figure, so the two can never disagree."""
    page = shop.get("/").text
    assert '"freeDeliveryUpTo": 15000' in page or '"freeDeliveryUpTo":15000' in page

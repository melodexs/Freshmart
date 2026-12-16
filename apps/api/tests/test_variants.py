"""Drink packaging variants: what a drink really comes in, and how a chosen pack survives the cart.

The four supported brands are Coca-Cola, Pepsi, Malt and Desperados. A variant is an existing
option that names its packaging, so nothing here invents a pack, a price or a photo.
"""

from __future__ import annotations

import asyncio
import re

import pytest


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# Test-only prices. The live shop sells Desperados Bottle and Can at N1,000 each (checked on
# 16 December 2026). The fixture below deliberately prices the can differently so a test can
# prove the price follows the packaging; no production price is copied or changed here.
TEST_BOTTLE_PRICE = 1000
TEST_CAN_PRICE = 1200


def add_product(**fields):
    from app import db

    product = {
        "id": "desperado",
        "name": "Desperado",
        "cat": "Drinks & Dairy",
        "sub": "",
        "brand": "",
        "emoji": "",
        "description": "",
        "image": "/media/im7c1970b8cfa986a5",
        "options": [
            {"label": "Bottle", "price": TEST_BOTTLE_PRICE, "pack": "Bottle"},
            {"label": "Can", "price": TEST_CAN_PRICE, "pack": "Can", "image": "/media/imcandec15"},
        ],
        "comparePrices": [None, None],
        "stock": None,
        "active": True,
        "featured": False,
        "sort": 99,
    }
    product.update(fields)
    run(db.save_product(product))
    return product


def chip_states(html: str) -> list[tuple[str, bool, bool]]:
    """Every packaging chip on a product page: (name, can be bought, shown as coming)."""
    out = []
    for tag in re.findall(r"<button[^>]*class=\"pack-chip[^\"]*\"[^>]*>", html):
        name = (re.search(r'data-pack="([^"]+)"', tag) or [None, ""])[1]
        out.append((name, 'data-available="true"' in tag, "disabled" in tag))
    return out


def packs_shown(html: str) -> list[str]:
    return [name for name, _, _ in chip_states(html)]


def options_of(html: str) -> list[dict[str, str]]:
    rows = re.findall(r"<option [^>]*>", html)
    out = []
    for row in rows:
        if "data-price" not in row:
            continue
        out.append(
            {
                "pack": (re.search(r'data-pack="([^"]*)"', row) or [None, ""])[1],
                "image": (re.search(r'data-image="([^"]*)"', row) or [None, ""])[1],
                "price": (re.search(r'data-price="([^"]*)"', row) or [None, ""])[1],
            }
        )
    return out


CUSTOMER = {
    "name": "Ada Obi",
    "phone": "08011111111",
    "email": "ada@example.com",
    "password": "secret123",
    "passwordConfirm": "secret123",
}


def signed_in(client):
    client.post("/api/auth/signup", json=CUSTOMER)
    return client


def place(client, items):
    return client.post(
        "/api/orders",
        json={
            "items": items,
            "address": "12 Market Rd",
            "phone": "08022222222",
            "city": "Otukpo",
            "payMethod": "delivery",
        },
    )


# The approved matrix, exactly as the CEO set it out: three packagings for the three brands that
# are adding bottles and cans, and bottles and cans only for Desperados. The first entry of each
# "sells" list is the packaging that has a priced size today; the rest are listed, not yet priced.
APPROVED = {
    "p13": {"offers": ["Plastic", "Bottle", "Can"], "sells": ["Plastic"]},
    "p25": {"offers": ["Plastic", "Bottle", "Can"], "sells": ["Plastic"]},
    "p26": {"offers": ["Plastic", "Bottle", "Can"], "sells": ["Bottle"]},
    "desperado": {"offers": ["Bottle", "Can"], "sells": ["Bottle", "Can"]},
}


def test_every_approved_packaging_is_offered_on_its_page(client):
    """Coca-Cola, Pepsi and Malt offer Plastic, Bottle and Can; Desperados offers Bottle and Can."""
    add_product()  # the production-only drink, so the page exists in the test database
    for pid, spec in APPROVED.items():
        shown = packs_shown(client.get(f"/product/{pid}").text)
        assert shown == spec["offers"], f"{pid} offers {shown}"


def test_desperados_never_offers_plastic(client):
    add_product()
    html = client.get("/product/desperado").text
    assert "Plastic" not in packs_shown(html)
    assert 'data-pack="Plastic"' not in html
    assert "Plastic is coming" not in html


def test_only_the_packaging_with_a_priced_size_can_be_bought(client):
    add_product()
    for pid, spec in APPROVED.items():
        states = chip_states(client.get(f"/product/{pid}").text)
        buyable = [name for name, can_buy, _ in states if can_buy]
        coming = [name for name, _, soon in states if soon]
        assert buyable == spec["sells"], f"{pid} buyable {buyable}"
        assert coming == [pk for pk in spec["offers"] if pk not in spec["sells"]], pid


def test_every_approved_packaging_has_its_own_slot_and_its_photo(client):
    """One slot per offered packaging; a slot with a photo serves it, an empty slot falls back."""
    from app import db

    add_product(packImages={"Bottle": "", "Can": ""})
    expected = {
        "p13": {
            "Plastic": "/static/products/p13-plastic.webp",
            "Bottle": "",
            "Can": "/static/products/p13-can.webp",
        },
        "p25": {
            "Plastic": "/static/products/p25-plastic.webp",
            "Bottle": "/static/products/p25-bottle.webp",
            "Can": "/static/products/p25-can.webp",
        },
        "p26": {
            "Plastic": "/static/products/p26-plastic.webp",
            "Bottle": "/static/products/p26-bottle.webp",
            "Can": "/static/products/p26-can.webp",
        },
        "desperado": {"Bottle": "", "Can": ""},
    }
    for pid, slots in expected.items():
        stored = run(db.get_product(pid))["packImages"]
        assert stored == slots, f"{pid} slots {stored}"


def test_the_four_drinks_keep_the_prices_they_have_today(client):
    """Adding packaging must not touch a price, a label or a size that already exists."""
    from app import db

    add_product()
    expected = {
        "p13": [
            ("1 plastic", 450),
            ("6 plastics", 2400),
            ("12 plastics", 4700),
            ("24 plastics", 9200),
        ],
        "p25": [
            ("1 plastic", 450),
            ("6 plastics", 2400),
            ("12 plastics", 4700),
            ("24 plastics", 9200),
        ],
        "p26": [
            ("1 bottle", 500),
            ("6 bottles", 2800),
            ("12 bottles", 5500),
            ("24 bottles", 10800),
        ],
        "desperado": [("Bottle", TEST_BOTTLE_PRICE), ("Can", TEST_CAN_PRICE)],
    }
    for pid, rows in expected.items():
        got = [(o["label"], o["price"]) for o in run(db.get_product(pid))["options"]]
        assert got == rows, f"{pid} prices changed: {got}"


def test_a_coming_packaging_cannot_be_bought_through_the_api(client):
    """No size exists for a coming packaging, so no option index can reach it."""
    from app import db

    add_product()
    product = run(db.get_product("p13"))
    assert [o.get("pack") for o in product["options"]] == ["Plastic"] * 4
    assert 4 == len(product["options"]), "there is no bottle or can size to buy"

    signed_in(client)
    for index in (4, 5, 99):
        r = place(client, [{"productId": "p13", "optionIndex": index, "qty": 1}])
        assert r.status_code == 400, index
        assert "no longer available" in r.json()["error"]


def test_a_coming_packaging_can_be_named_but_not_sold(client):
    """Even if a size were typed with a packaging and no price, checkout refuses it."""
    from app import db

    add_product()
    product = run(db.get_product("p13"))
    product["options"] = product["options"] + [{"label": "1 bottle", "price": 0, "pack": "Bottle"}]
    run(db.save_product(product))

    signed_in(client)
    r = place(client, [{"productId": "p13", "optionIndex": 4, "qty": 1}])
    assert r.status_code == 400
    assert "no longer available" in r.json()["error"]


def test_desperados_shows_both_packagings_it_sells(client):
    add_product()
    html = client.get("/product/desperado").text
    assert packs_shown(html) == ["Bottle", "Can"]
    # every pack chip is a radio with one of them already chosen
    group = html[
        html.index("data-pack-group") : html.index("</div>", html.index("data-pack-group"))
    ]
    assert group.count('role="radio"') == 2
    assert group.count('aria-checked="true"') == 1
    assert group.count('aria-checked="false"') == 1


def test_each_variant_carries_its_own_photo_and_price(client):
    add_product()
    opts = options_of(client.get("/product/desperado").text)
    bottle = next(o for o in opts if o["pack"] == "Bottle")
    can = next(o for o in opts if o["pack"] == "Can")
    assert bottle["price"] == "1000" and can["price"] == "1200"
    assert bottle["image"] == ""  # no approved can/bottle photo of its own yet
    assert can["image"] == "/media/imcandec15"
    # the product's own photo is there to fall back on
    assert 'data-base-photo="/media/im7c1970b8cfa986a5"' in client.get("/product/desperado").text


def test_a_drink_without_packaging_keeps_the_plain_size_selector(client):
    html = client.get("/product/p1").text  # Local Rice, sold in cups
    assert packs_shown(html) == []
    assert "data-pack-select" not in html
    assert "pack-pick" not in html


def test_products_that_predate_variants_are_untouched(client):
    from app import db

    p1 = run(db.get_product("p1"))
    assert all("pack" not in o for o in p1["options"])
    assert p1["options"][0]["price"] == 400


def test_admin_can_save_packaging_and_a_variant_photo(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    body = {
        "id": "fanta",
        "name": "Fanta",
        "cat": "Drinks & Dairy",
        "options": [
            {"label": "1 plastic", "price": 500, "pack": "Plastic"},
            {"label": "1 can", "price": 700, "pack": "Can", "image": "/media/im0123456789abcdef"},
        ],
    }
    r = client.post("/api/store/admin/products", json=body, headers={"x-staff-key": "staff-key"})
    assert r.status_code == 200, r.text
    from app import db

    saved = run(db.get_product("fanta"))
    assert [o.get("pack") for o in saved["options"]] == ["Plastic", "Can"]
    assert saved["options"][1]["image"] == "/media/im0123456789abcdef"


def test_admin_refuses_a_packaging_it_does_not_sell(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    body = {
        "id": "fanta",
        "name": "Fanta",
        "cat": "Drinks & Dairy",
        "options": [{"label": "1 carton", "price": 500, "pack": "Carton"}],
    }
    r = client.post("/api/store/admin/products", json=body, headers={"x-staff-key": "staff-key"})
    assert r.status_code == 400
    assert "Bottle, Plastic or Can" in r.json()["error"]


def test_admin_refuses_a_variant_photo_that_is_not_an_upload(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    body = {
        "id": "fanta",
        "name": "Fanta",
        "cat": "Drinks & Dairy",
        "options": [
            {"label": "1 can", "price": 700, "pack": "Can", "image": "javascript:alert(1)"}
        ],
    }
    r = client.post("/api/store/admin/products", json=body, headers={"x-staff-key": "staff-key"})
    assert r.status_code == 400
    assert "photo for 1 can" in r.json()["error"]


def test_two_packagings_of_one_drink_become_two_order_lines(client):
    signed_in(client)
    add_product()
    r = place(
        client,
        [
            {"productId": "desperado", "optionIndex": 0, "qty": 1},
            {"productId": "desperado", "optionIndex": 1, "qty": 2},
        ],
    )
    assert r.status_code == 200, r.text
    lines = r.json()["order"]["items"]
    assert [line["name"] for line in lines] == ["Desperado (Bottle)", "Desperado (Can)"]
    assert [line["price"] for line in lines] == [1000, 1200]
    assert [line["qty"] for line in lines] == [1, 2]
    assert r.json()["order"]["subtotal"] == 1000 + 2400


def test_the_order_says_the_packaging_and_the_size(client):
    signed_in(client)
    r = place(client, [{"productId": "p13", "optionIndex": 0, "qty": 1}])
    assert r.status_code == 200, r.text
    line = r.json()["order"]["items"][0]
    # "1 plastic" already names the packaging, so it is not repeated
    assert line["name"] == "Coca-Cola (1 plastic)"
    assert line["price"] == 450
    assert line["optionIndex"] == 0


def test_the_saved_order_keeps_the_packaging_for_order_history(client):
    signed_in(client)
    from app import db

    add_product()
    r = place(client, [{"productId": "desperado", "optionIndex": 1, "qty": 1}])
    order_id = r.json()["order"]["id"]
    saved = run(db.get_order(order_id))
    assert saved["items"][0]["name"] == "Desperado (Can)"
    assert saved["items"][0]["productId"] == "desperado"
    assert saved["items"][0]["optionIndex"] == 1


def test_quantity_changes_price_the_chosen_variant(client):
    signed_in(client)
    add_product()
    r = place(client, [{"productId": "desperado", "optionIndex": 1, "qty": 3}])
    assert r.status_code == 200, r.text
    order = r.json()["order"]
    assert order["items"][0]["qty"] == 3
    assert order["subtotal"] == 3600


def test_a_variant_of_an_out_of_stock_drink_cannot_be_bought(client):
    signed_in(client)
    add_product(stock=0)
    r = place(client, [{"productId": "desperado", "optionIndex": 1, "qty": 1}])
    assert r.status_code == 409
    assert "out of stock" in r.json()["error"]


def test_a_bad_option_index_is_still_refused(client):
    signed_in(client)
    add_product()
    r = place(client, [{"productId": "desperado", "optionIndex": 9, "qty": 1}])
    assert r.status_code == 400


def test_packaging_chips_are_big_enough_to_tap(client):
    # The chip rules live in premium.css, which is loaded after styles.css on every page.
    css = client.get("/static/premium.css").text
    chip = re.search(r"\.pack-chip\{[^}]*\}", css)
    assert chip, "the packaging chip style is missing"
    assert "min-height:44px" in chip.group(0)


def test_the_switcher_script_is_only_loaded_where_it_is_used(client):
    assert "/static/js/variants.js" in client.get("/product/p13").text
    assert client.get("/static/js/variants.js").status_code == 200
    assert "/static/js/variants.js" not in client.get("/").text


def test_catalogue_packs_lists_packagings_in_the_shops_order(client):
    from app import catalogue

    product = {
        "options": [
            {"label": "a", "pack": "Can"},
            {"label": "b"},
            {"label": "c", "pack": "Can"},
            {"label": "d", "pack": "Bottle"},
        ]
    }
    # Plastic, Bottle, Can however the sizes were typed, so the chips never jump about
    assert catalogue.packs(product) == ["Bottle", "Can"]
    assert catalogue.packs({"options": [{"label": "a"}]}) == []
    assert catalogue.packs({"options": [], "packImages": {"Can": "", "Plastic": ""}}) == [
        "Plastic",
        "Can",
    ]


@pytest.mark.parametrize("pid", ["p13", "p25", "p26"])
def test_supported_brands_still_price_every_size(client, pid):
    from app import db

    product = run(db.get_product(pid))
    assert len(product["options"]) >= 1
    for option in product["options"]:
        assert option["pack"] in {"Bottle", "Plastic", "Can"}
        assert isinstance(option["price"], int) and option["price"] > 0


def test_a_label_that_does_not_name_the_packaging_gets_it_added(client):
    signed_in(client)
    add_product(
        options=[
            # test-only prices, not the shop's: 50cl and 33cl are a shape no live drink has
            {"label": "50cl", "price": 700, "pack": "Bottle"},
            {"label": "33cl", "price": 600, "pack": "Can"},
        ],
        comparePrices=[None, None],
    )
    r = place(
        client,
        [
            {"productId": "desperado", "optionIndex": 0, "qty": 1},
            {"productId": "desperado", "optionIndex": 1, "qty": 1},
        ],
    )
    assert r.status_code == 200, r.text
    assert [line["name"] for line in r.json()["order"]["items"]] == [
        "Desperado (Bottle, 50cl)",
        "Desperado (Can, 33cl)",
    ]


def test_admin_can_clear_a_variant_photo(client, monkeypatch):
    """Replacing a photo is an upload; removing one must leave the size and packaging alone."""
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    client.post(
        "/api/store/admin/products",
        json={
            "id": "fanta",
            "name": "Fanta",
            "cat": "Drinks & Dairy",
            "options": [
                {
                    "label": "1 can",
                    "price": 700,
                    "pack": "Can",
                    "image": "/media/im0123456789abcdef",
                }
            ],
        },
        headers={"x-staff-key": "staff-key"},
    )
    r = client.put(
        "/api/store/admin/products/fanta",
        json={
            "id": "fanta",
            "name": "Fanta",
            "cat": "Drinks & Dairy",
            "options": [{"label": "1 can", "price": 700, "pack": "Can", "image": ""}],
        },
        headers={"x-staff-key": "staff-key"},
    )
    assert r.status_code == 200, r.text
    from app import db

    saved = run(db.get_product("fanta"))
    assert saved["options"] == [{"label": "1 can", "price": 700, "pack": "Can"}]


def test_editing_a_plain_product_leaves_its_options_exactly_as_they_were(client, monkeypatch):
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    before = run(db.get_product("p1"))
    body = {
        "id": "p1",
        "name": before["name"],
        "cat": before["cat"],
        "options": [
            {"label": o["label"], "price": o["price"], "pack": "", "image": ""}
            for o in before["options"]
        ],
        "stock": "",
    }
    r = client.put("/api/store/admin/products/p1", json=body, headers={"x-staff-key": "staff-key"})
    assert r.status_code == 200, r.text
    after = run(db.get_product("p1"))
    assert after["options"] == before["options"]
    assert all("pack" not in o and "image" not in o for o in after["options"])
    assert after["price"] == before["price"] if "price" in before else True


def test_changing_a_variant_price_keeps_its_photo_and_packaging(client, monkeypatch):
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    client.post(
        "/api/store/admin/products",
        json={
            "id": "fanta",
            "name": "Fanta",
            "cat": "Drinks & Dairy",
            "options": [
                {
                    "label": "1 can",
                    "price": 700,
                    "pack": "Can",
                    "image": "/media/im0123456789abcdef",
                }
            ],
        },
        headers={"x-staff-key": "staff-key"},
    )
    r = client.put(
        "/api/store/admin/products/fanta",
        json={
            "id": "fanta",
            "name": "Fanta",
            "cat": "Drinks & Dairy",
            "options": [
                {
                    "label": "1 can",
                    "price": 750,
                    "pack": "Can",
                    "image": "/media/im0123456789abcdef",
                }
            ],
        },
        headers={"x-staff-key": "staff-key"},
    )
    assert r.status_code == 200, r.text
    saved = run(db.get_product("fanta"))
    assert saved["options"][0]["price"] == 750
    assert saved["options"][0]["image"] == "/media/im0123456789abcdef"
    assert saved["options"][0]["pack"] == "Can"


def test_a_variant_photo_is_the_one_the_page_offers(client):
    add_product()
    html = client.get("/product/desperado").text
    rows = options_of(html)
    assert [r["image"] for r in rows] == ["", "/media/imcandec15"]
    # the product photo is still the fallback for the variant that has no picture of its own
    assert 'data-base-photo="/media/im7c1970b8cfa986a5"' in html


def test_packaging_chips_wrap_on_a_phone(client):
    css = client.get("/static/premium.css").text
    rule = re.search(r"\.pack-select\{[^}]*\}", css)
    assert rule and "flex-wrap:wrap" in rule.group(0)
    assert "@media (max-width:520px)" in css


def test_an_update_that_omits_the_photo_keeps_the_existing_one(client, monkeypatch):
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    add_product()
    before = run(db.get_product("desperado"))
    assert before["image"], "the drink under test should already have a photo"
    body = {
        "id": "desperado",
        "name": before["name"],
        "cat": before["cat"],
        "options": [
            {"label": o["label"], "price": o["price"], "pack": o["pack"]} for o in before["options"]
        ],
    }
    r = client.put(
        "/api/store/admin/products/desperado", json=body, headers={"x-staff-key": "staff-key"}
    )
    assert r.status_code == 200, r.text
    after = run(db.get_product("desperado"))
    assert after["image"] == before["image"]
    assert [o["price"] for o in after["options"]] == [o["price"] for o in before["options"]]


def test_the_planned_update_changes_only_the_packaging(client, monkeypatch):
    """The body in docs/drink-variants-production-update.md repeats every field on purpose.

    This pins that: send the whole record with only `pack` added and nothing else moves. If a
    future field were dropped from the plan, this test would catch the silent loss.
    """
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    add_product(
        emoji="\U0001f964",
        description="Sold cold.",
        brand="Desperado",
        sub="Beer",
        sort=31,
        featured=True,
        stock=7,
        options=[
            {"label": "Bottle", "price": 1000},
            {"label": "Can", "price": 1000},
        ],
        comparePrices=[1200, None],
    )
    before = run(db.get_product("desperado"))
    body = {
        "id": before["id"],
        "name": before["name"],
        "cat": before["cat"],
        "sub": before["sub"],
        "brand": before["brand"],
        "emoji": before["emoji"],
        "description": before["description"],
        "image": before["image"],
        "stock": before["stock"],
        "active": before["active"],
        "featured": before["featured"],
        "sort": before["sort"],
        "options": [
            {"label": "Bottle", "price": 1000, "pack": "Bottle", "was": 1200},
            {"label": "Can", "price": 1000, "pack": "Can"},
        ],
    }
    r = client.put(
        "/api/store/admin/products/desperado", json=body, headers={"x-staff-key": "staff-key"}
    )
    assert r.status_code == 200, r.text
    after = run(db.get_product("desperado"))

    for field in (
        "name",
        "cat",
        "sub",
        "brand",
        "emoji",
        "description",
        "image",
        "stock",
        "active",
        "featured",
        "sort",
    ):
        assert after[field] == before[field], (
            f"{field} changed: {before[field]!r} -> {after[field]!r}"
        )
    assert [o["label"] for o in after["options"]] == [o["label"] for o in before["options"]]
    assert [o["price"] for o in after["options"]] == [o["price"] for o in before["options"]]
    assert after["comparePrices"] == before["comparePrices"]
    assert [o.get("pack") for o in after["options"]] == ["Bottle", "Can"]


def test_an_update_that_leaves_a_field_out_clears_it(client, monkeypatch):
    """Why the plan repeats every field: the validator rebuilds the product from the body."""
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    add_product(emoji="\U0001f964", description="Sold cold.")
    body = {
        "id": "desperado",
        "name": "Desperado",
        "cat": "Drinks & Dairy",
        "options": [
            {"label": o["label"], "price": o["price"], "pack": o.get("pack")}
            for o in run(db.get_product("desperado"))["options"]
        ],
    }
    r = client.put(
        "/api/store/admin/products/desperado", json=body, headers={"x-staff-key": "staff-key"}
    )
    assert r.status_code == 200, r.text
    after = run(db.get_product("desperado"))
    assert after["emoji"] == "" and after["description"] == ""


def test_the_starter_list_can_never_overwrite_a_live_price(client):
    """Prices in the repo's products.py are starter values only; the database is the truth."""
    from app import catalogue, db

    product = run(db.get_product("p13"))
    product["options"] = [{"label": "1 plastic", "price": 5000, "pack": "Plastic"}]
    run(db.save_product(product))
    assert run(catalogue.seed_if_empty()) == 0
    live = run(db.get_product("p13"))
    assert live["options"][0]["price"] == 5000, "a restart must not restore the starter price"


def test_every_packaging_a_drink_sells_has_its_own_photo_slot(client, monkeypatch):
    """A drink gets a slot for each packaging it is listed in, and the slot keeps no photo yet."""
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    body = {
        "id": "coke",
        "name": "Coca-Cola",
        "cat": "Drinks & Dairy",
        "options": [{"label": "1 plastic", "price": 500, "pack": "Plastic"}],
        "packImages": {"Plastic": "", "Bottle": "", "Can": ""},
    }
    r = client.post("/api/store/admin/products", json=body, headers={"x-staff-key": "staff-key"})
    assert r.status_code == 200, r.text
    saved = run(db.get_product("coke"))
    assert saved["packImages"] == {"Plastic": "", "Bottle": "", "Can": ""}


def test_a_drink_only_gets_slots_for_the_packagings_it_is_listed_in(client, monkeypatch):
    """Desperados sells bottles and cans, so it must not be given a plastic slot."""
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    body = {
        "id": "desp",
        "name": "Desperados",
        "cat": "Drinks & Dairy",
        "options": [
            {"label": "Bottle", "price": 1000, "pack": "Bottle"},
            {"label": "Can", "price": 1000, "pack": "Can"},
        ],
    }
    assert (
        client.post(
            "/api/store/admin/products", json=body, headers={"x-staff-key": "staff-key"}
        ).status_code
        == 200
    )
    assert set(run(db.get_product("desp"))["packImages"]) == {"Bottle", "Can"}


def test_a_size_keeps_its_packaging_even_when_the_form_forgets_the_slot(client, monkeypatch):
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    body = {
        "id": "malt",
        "name": "Malt",
        "cat": "Drinks & Dairy",
        "options": [{"label": "1 bottle", "price": 500, "pack": "Bottle"}],
    }
    client.post("/api/store/admin/products", json=body, headers={"x-staff-key": "staff-key"})
    assert "Bottle" in run(db.get_product("malt"))["packImages"]


def test_a_photo_for_one_packaging_leaves_the_others_alone(client, monkeypatch):
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    base = {
        "id": "coke",
        "name": "Coca-Cola",
        "cat": "Drinks & Dairy",
        "options": [{"label": "1 plastic", "price": 500, "pack": "Plastic"}],
    }
    client.post("/api/store/admin/products", json=base, headers={"x-staff-key": "staff-key"})
    first = {**base, "packImages": {"Plastic": "/media/im0111111111111111"}}
    assert (
        client.put(
            "/api/store/admin/products/coke", json=first, headers={"x-staff-key": "staff-key"}
        ).status_code
        == 200
    )
    second = {**base, "packImages": {"Bottle": "/media/im0222222222222222"}}
    assert (
        client.put(
            "/api/store/admin/products/coke", json=second, headers={"x-staff-key": "staff-key"}
        ).status_code
        == 200
    )
    slots = run(db.get_product("coke"))["packImages"]
    assert slots == {
        "Plastic": "/media/im0111111111111111",
        "Bottle": "/media/im0222222222222222",
    }, "each photo stays in its own slot and neither is wiped"


def test_a_packaging_photo_must_be_an_upload(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    body = {
        "id": "coke",
        "name": "Coca-Cola",
        "cat": "Drinks & Dairy",
        "options": [{"label": "1 plastic", "price": 500, "pack": "Plastic"}],
        "packImages": {"Can": "http://somewhere.example/can.jpg"},
    }
    r = client.post("/api/store/admin/products", json=body, headers={"x-staff-key": "staff-key"})
    assert r.status_code == 400
    assert "Can photo" in r.json()["error"]


def test_an_update_that_omits_the_packaging_photos_keeps_them(client, monkeypatch):
    from app import config, db

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    body = {
        "id": "coke",
        "name": "Coca-Cola",
        "cat": "Drinks & Dairy",
        "options": [{"label": "1 plastic", "price": 500, "pack": "Plastic"}],
        "packImages": {"Can": "/media/im0333333333333333"},
    }
    client.post("/api/store/admin/products", json=body, headers={"x-staff-key": "staff-key"})
    lean = {k: v for k, v in body.items() if k != "packImages"}
    assert (
        client.put(
            "/api/store/admin/products/coke", json=lean, headers={"x-staff-key": "staff-key"}
        ).status_code
        == 200
    )
    assert run(db.get_product("coke"))["packImages"]["Can"] == "/media/im0333333333333333"


def test_the_page_offers_a_photo_slot_for_every_packaging(client):
    add_product(packImages={"Bottle": "/media/im0444444444444444"})
    html = client.get("/product/desperado").text
    chips = re.findall(
        r'class="pack-chip"[^>]*data-pack="([^"]+)"[^>]*data-pack-image="([^"]*)"', html
    )
    assert chips == [("Bottle", "/media/im0444444444444444"), ("Can", "")]


def test_a_packaging_photo_wins_over_a_size_photo_on_the_page(client):
    add_product(
        packImages={"Can": "/media/im0555555555555555"},
        options=[
            {
                "label": "Bottle",
                "price": 1000,
                "pack": "Bottle",
                "image": "/media/im0666666666666666",
            },
            {"label": "Can", "price": 1200, "pack": "Can", "image": "/media/im0777777777777777"},
        ],
    )
    html = client.get("/product/desperado").text
    slots = dict(re.findall(r'data-pack="([^"]+)"[^>]*data-pack-image="([^"]*)"', html))
    assert slots["Can"] == "/media/im0555555555555555"
    # the packaging with no slot keeps its own size photo, and the product photo stays the fallback
    assert slots["Bottle"] == ""
    assert 'data-base-photo="/media/im7c1970b8cfa986a5"' in html


def test_coca_cola_offers_plastic_bottle_and_can_once_its_slots_list_them(client):
    """The approved production update lists three packagings; only plastic has a price yet."""
    from app import db

    product = run(db.get_product("p13"))
    product["packImages"] = {"Plastic": "", "Bottle": "", "Can": ""}
    run(db.save_product(product))

    html = client.get("/product/p13").text
    assert chip_states(html) == [
        ("Plastic", True, False),
        ("Bottle", False, True),
        ("Can", False, True),
    ]
    # the sizes a customer can pick are still only the plastic ones
    assert {row["pack"] for row in options_of(html)} == {"Plastic"}
    assert "Bottle and Can are coming to Coca-Cola once the price and size are confirmed." in html


def test_pepsi_and_malt_offer_the_same_three_packagings(client):
    """Pepsi sells plastic today and Malt bottles, so only that one packaging is buyable."""
    from app import db

    expected = {"p25": "Plastic", "p26": "Bottle"}
    for pid, selling in expected.items():
        product = run(db.get_product(pid))
        product["packImages"] = {"Plastic": "", "Bottle": "", "Can": ""}
        run(db.save_product(product))
        states = chip_states(client.get(f"/product/{pid}").text)
        assert [name for name, _, _ in states] == ["Plastic", "Bottle", "Can"]
        buyable = [name for name, can_buy, _ in states if can_buy]
        coming = [name for name, _, soon in states if soon]
        assert buyable == [selling], pid
        assert coming == [pk for pk in ("Plastic", "Bottle", "Can") if pk != selling], pid


def test_desperados_offers_only_bottle_and_can_and_both_are_buyable(client):
    add_product(packImages={"Bottle": "", "Can": ""})
    states = chip_states(client.get("/product/desperado").text)
    assert states == [("Bottle", True, False), ("Can", True, False)], "no plastic chip at all"


def test_a_listed_packaging_with_no_price_cannot_be_bought(client):
    """A packaging can be listed before it is priced; nothing may be sold at that price."""
    from app import catalogue

    add_product(
        packImages={"Bottle": "", "Can": ""},
        options=[
            {"label": "Bottle", "price": TEST_BOTTLE_PRICE, "pack": "Bottle"},
            {"label": "Can", "price": 0, "pack": "Can"},
        ],
    )
    assert run(catalogue.find_option("desperado", 1)) is None
    signed_in(client)
    r = place(client, [{"productId": "desperado", "optionIndex": 1, "qty": 1}])
    assert r.status_code == 400
    assert "no longer available" in r.json()["error"]


def test_a_packaging_photo_can_be_supplied_before_the_packaging_is_priced(client):
    """Coca-Cola bottle has a slot and a photo, no size and no price: it is shown, not sold."""
    from app import db

    product = run(db.get_product("p13"))
    product["packImages"] = {"Plastic": "", "Bottle": "/media/im0a0a0a0a0a0a0a0a"}
    run(db.save_product(product))

    html = client.get("/product/p13").text
    slots = dict(re.findall(r'data-pack="([^"]+)"[^>]*data-pack-image="([^"]*)"', html))
    assert slots["Bottle"] == "/media/im0a0a0a0a0a0a0a0a"
    assert chip_states(html) == [("Plastic", True, False), ("Bottle", False, True)]


def test_a_drink_with_no_slots_still_offers_the_packaging_its_sizes_name(client):
    """Older rows have no slots; a priced size must never be hidden by a missing slot."""
    from app import db

    product = run(db.get_product("p26"))
    product["packImages"] = {}
    run(db.save_product(product))
    assert chip_states(client.get("/product/p26").text) == [("Bottle", True, False)]


def test_every_packaging_photo_shipped_with_the_shop_exists_and_is_light(client):
    """The eight supplied photographs are files in the shop, small enough for a phone."""
    from app import templating

    photos = [
        "p13-plastic.webp",
        "p13-can.webp",
        "p25-plastic.webp",
        "p25-bottle.webp",
        "p25-can.webp",
        "p26-plastic.webp",
        "p26-bottle.webp",
        "p26-can.webp",
    ]
    for name in photos:
        path = templating.PHOTO_DIR / name
        assert path.is_file(), f"{name} is missing"
        assert path.stat().st_size < 120 * 1024, f"{name} is too heavy"


def test_a_packaging_without_a_photograph_shows_the_product_photograph(client):
    """Coca-Cola bottle has no supplied photo yet, so the page keeps the product photo."""
    from app import db

    add_product()
    product = run(db.get_product("p13"))
    assert product["packImages"]["Bottle"] == ""
    html = client.get("/product/p13").text
    slots = dict(re.findall(r'data-pack="([^"]+)"[^>]*data-pack-image="([^"]*)"', html))
    assert slots["Bottle"] == ""
    # the page carries the product photo as its base, which is what an empty slot falls back to
    assert 'data-base-photo="/static/products/p13.webp"' in html


def test_the_two_packagings_desperados_sells_switch_their_own_photograph(client):
    """Desperados has no packaging photo yet, so both keep the product photo and never break."""
    add_product(packImages={"Bottle": "", "Can": ""})
    html = client.get("/product/desperado").text
    assert 'data-base-photo="/media/im7c1970b8cfa986a5"' in html
    assert chip_states(html) == [("Bottle", True, False), ("Can", True, False)]

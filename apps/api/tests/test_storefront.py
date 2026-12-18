"""The redesigned storefront: homepage sections, product pages, favourites and the grid filters."""

from __future__ import annotations

import asyncio
import re

SIGNUP = {
    "name": "Ada",
    "phone": "08011111111",
    "email": "ada@example.com",
    "password": "secret123",
    "passwordConfirm": "secret123",
}


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def edit(pid, **changes):
    from app import db

    p = run(db.get_product(pid))
    p.update(changes)
    run(db.save_product(p))


def cards(html):
    return re.findall(r'data-product-id="([^"]+)"', html)


def test_home_has_the_approved_headline_and_both_buttons(client):
    h = client.get("/").text
    # The visible words must be the approved identity's slogan; styling tags don't count.
    heading = re.search(r"<h1>(.*?)</h1>", h, re.S).group(1)
    assert " ".join(re.sub(r"<[^>]+>", " ", heading).split()) == "Shop Smart. Live Better."
    assert "Start shopping" in h and "See the bakery" in h
    assert "Okwui&#39;s Grocery Store" in h and "Grocery Store" in h


def test_home_nav_has_every_link_the_brief_asks_for(client):
    h = client.get("/").text
    from app import catalogue

    # Department navigation is built from the real catalogue, plus the shop-wide entries.
    for cat in run(catalogue.categories()):
        assert cat.replace("&", "&amp;") in h, f"{cat} missing from the navigation"
    for label in ("All categories", "Special offers"):
        assert label in h
    assert 'type="search"' in h and 'id="cartCount"' in h
    # Account, orders and tracking stay reachable from the header.
    for element in ("ordersBtn", "trackBtn", "account-area", "ogsMenuBtn", "ogsDrawer"):
        assert f'id="{element}"' in h


def test_offers_link_points_at_a_destination_that_still_exists(client):
    h = client.get("/").text
    assert 'href="/#offers"' in h, "the offers entry links to the offers section"
    # every nav destination resolves to a real element on the page
    for anchor_id in ("catalog", "categories", "offers", "about", "contact", "bakery"):
        assert f'id="{anchor_id}"' in h


def test_the_home_page_has_no_category_chip_strip(client):
    h = client.get("/").text
    assert 'id="catNav"' not in h, "the duplicate category-chip strip was removed from the homepage"
    # Filtering now runs from the Shop by category cards and the search panel, not from chips.
    assert h.count('class="cat-card"') == 7
    assert "hx-vals='{\"cat\": &#34;Foodstuff&#34;}'" in h
    assert 'id="activeCat"' in h and 'id="sortSelect"' in h and 'id="searchInput"' in h


def test_category_cards_come_from_real_stock_and_never_link_to_empty_shelves(client):
    h = client.get("/").text
    block = h[h.index('id="categories"') : h.index('id="catalog"')]
    names = re.findall(r"<strong>([^<]+)</strong><small>(\d+) product", block)
    assert len(names) == 7 and all(int(n) >= 1 for _, n in names)
    assert ("Foodstuff", "6") in names


def test_a_new_category_in_the_admin_makes_a_new_card(client):
    from app import db

    run(
        db.save_product(
            {
                "id": "x1",
                "name": "Frozen Fish",
                "cat": "Meat & Fish",
                "options": [{"label": "1kg", "price": 3000}],
                "sort": 99,
            }
        )
    )
    assert "Meat &amp; Fish" in client.get("/").text


def test_the_home_page_shelves_show_real_products_only(client):
    """The directive restores featured, popular, offers, bakery and drinks sections.
    Every card in them must be a real product with its real price."""
    from app import catalogue

    h = client.get("/").text
    assert "Popular right now" in h and "Special offers" in h and "Bread, fresh from the shelf" in h
    assert "Cold drinks, clear choices" in h
    real = {p["id"] for p in run(catalogue.all_products())}
    shelf_cards = (
        set(cards(h.split('id="featured"')[1].split('id="offers"')[0]))
        if 'id="featured"' in h
        else set()
    )
    assert shelf_cards and shelf_cards <= real, "featured cards must be real catalogue products"
    # No invented social proof or fake urgency anywhere on the page.
    low = h.lower()
    for invented in ("verified buyer", "5 stars", "hurry", "only today", "limited time"):
        assert invented not in low


def test_a_discount_only_appears_when_a_real_comparison_price_exists(client):
    """No shelf may show a reduction the catalogue cannot back up."""
    from app import catalogue

    before = client.get("/").text
    assert "% off" not in before, "nothing is discounted in a fresh catalogue"
    edit(
        "p3",
        comparePrices=[900]
        + [None]
        * (len(run(__import__("app.db", fromlist=["db"]).get_product("p3"))["options"]) - 1),
    )
    after = client.get("/").text
    assert "% off" in after, "a real comparison price must surface as a genuine reduction"
    assert run(catalogue.shelf(section="offers")), "the offers shelf now has a real product"


def test_the_home_page_never_invents_reviews_and_the_newsletter_is_real(client):
    h = client.get("/").text
    low = h.lower()
    # No invented social proof. (The testimonials section only exists once real reviews do.)
    assert "testimonial" not in low and "5 stars" not in low and "verified buyer" not in low
    # The newsletter box must be a working form: a real field, and a script that posts to a real route.
    assert 'id="newsForm"' in h and 'name="email"' in h and "/static/js/newsletter.js" in h
    assert "/api/newsletter" in client.get("/static/js/newsletter.js").text
    assert client.post("/api/newsletter", json={"email": "check@example.com"}).status_code == 200


def test_trust_faq_and_contact_sections_exist(client):
    h = client.get("/").text
    for t in (
        "Delivery you can plan around",
        "Before you order",
        "Get in touch",
        "Track every order",
        "Pay on Delivery",
    ):
        assert t in h
    assert "We never ask for card details" in h


def test_faq_lists_the_real_delivery_areas(client, monkeypatch):
    from app import db

    run(
        db.set_setting(
            "delivery_areas", [{"name": "Otukpo", "fee": 800}, {"name": "Ugbokpo", "fee": 1500}]
        )
    )
    h = client.get("/").text
    assert "Otukpo, Ugbokpo" in h
    assert "Free delivery on goods up to ₦15,000" in h
    assert "Delivery from" not in h, "the old 'Delivery from' claim must be gone"


def test_bank_transfer_is_only_advertised_when_an_account_is_set(client):
    from app import db

    assert "bank transfer" in client.get("/").text.lower()
    run(db.set_setting("bank_details", {}))
    # Nothing above the trust section may advertise a transfer the store cannot accept.
    assert "bank transfer" not in client.get("/").text.lower().split('id="about"')[0]


def test_price_filter_in_the_grid(client):
    ids = cards(client.get("/ui/products", params={"min": "1000", "max": "3000"}).text)
    assert ids and len(ids) < 28
    assert cards(client.get("/ui/products", params={"min": "99999999"}).text) == []


def test_junk_price_filters_are_ignored_not_crashing(client):
    for v in ("abc", "-5", "1e9", "9" * 30, "1; drop table"):
        assert client.get("/ui/products", params={"min": v, "max": v}).status_code == 200


def test_discounted_products_show_a_badge_and_the_old_price(client):
    edit("p1", comparePrices=[500, None, None, None])
    h = client.get("/ui/products", params={"q": "local rice"}).text
    assert "20% off" in h and "₦500" in h and "<s " in h


def test_sold_out_product_has_no_add_button_but_is_listed(client):
    edit("p1", stock=0)
    h = client.get("/ui/products", params={"q": "local rice"}).text
    card = h[h.index('data-product-id="p1"') :]
    card = card[: card.index("</div>\n  </div>") if "</div>\n  </div>" in card else len(card)]
    assert "Out of stock" in card and "qtyArea" not in card.split("product-data")[0]


def test_every_card_links_to_its_product_page(client):
    h = client.get("/ui/products").text
    assert h.count('href="/product/') >= 28 * 2


def test_product_page_shows_the_details_the_brief_asks_for(client):
    edit(
        "p1",
        description="Clean, stone-free local rice.",
        comparePrices=[500, None, None, None],
        stock=3,
    )
    h = client.get("/product/p1").text
    for part in (
        "Local Rice",
        "Clean, stone-free local rice.",
        "₦400",
        "₦500",
        "20% off",
        "Only 3 left",
        "qtyArea",
        "You may also like",
        "Foodstuff",
    ):
        assert part in h, part
    assert "<h1>Local Rice</h1>" in h


def test_product_page_for_an_unknown_or_hidden_product_is_a_proper_404(client):
    assert client.get("/product/nope").status_code == 404
    edit("p1", active=False)
    r = client.get("/product/p1")
    assert r.status_code == 404 and "could not find" in r.text


def test_product_page_escapes_admin_typed_text(client):
    edit("p1", description="<script>alert(1)</script>", name="Rice <b>X</b>")
    h = client.get("/product/p1").text
    assert "<script>alert(1)</script>" not in h and "&lt;script&gt;" in h and "<b>X</b>" not in h


def test_favourites_need_sign_in_and_ask_the_page_to_open_the_sign_in_dialog(client):
    r = client.post("/ui/favourites/p1")
    assert r.status_code == 200, "htmx ignores error responses, so the visitor would see nothing"
    assert "need-signin" in r.headers["hx-trigger"] and "Sign in to save" in r.headers["hx-trigger"]
    assert "♡" in r.text and 'aria-pressed="false"' in r.text, "the heart stays off"
    assert cards(client.get("/ui/products", params={"favs": "1"}).text) == []


def test_favourites_toggle_and_persist_per_customer(client):
    client.post("/api/auth/signup", json=SIGNUP)
    on = client.post("/ui/favourites/p1")
    assert on.status_code == 200 and "♥" in on.text and 'aria-pressed="true"' in on.text
    assert cards(client.get("/ui/products", params={"favs": "1"}).text) == ["p1"]
    off = client.post("/ui/favourites/p1")
    assert "♡" in off.text and 'aria-pressed="false"' in off.text
    assert cards(client.get("/ui/products", params={"favs": "1"}).text) == []


def test_empty_favourites_explain_how_to_add_one(client):
    client.post("/api/auth/signup", json=SIGNUP)
    assert "Tap the ♡" in client.get("/ui/products", params={"favs": "1"}).text


def test_one_customers_favourites_are_not_visible_to_another(client):
    client.post("/api/auth/signup", json=SIGNUP)
    client.post("/ui/favourites/p1")
    client.post("/api/auth/logout")
    client.post(
        "/api/auth/signup", json={**SIGNUP, "email": "bola@example.com", "phone": "08033333333"}
    )
    assert cards(client.get("/ui/products", params={"favs": "1"}).text) == []


def test_favouriting_an_unknown_product_is_refused(client):
    client.post("/api/auth/signup", json=SIGNUP)
    assert client.post("/ui/favourites/nope").status_code == 404


def test_section_headings_match_what_is_shown(client):
    assert "Special offers" in client.get("/ui/products", params={"section": "offers"}).text
    assert "Best sellers" in client.get("/ui/products", params={"section": "best"}).text
    assert "Your favourites" in client.get("/ui/products", params={"favs": "1"}).text
    assert "Foodstuff" in client.get("/ui/products", params={"cat": "Foodstuff"}).text


def test_every_page_that_loads_the_shop_script_has_every_element_it_requires(client):
    """The script throws on start-up if an element it needs is missing, and the cart then silently
    stops working. Check each page against the ids the script actually asks for."""
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "web" / "src"
    needed = set()
    for f in src.glob("*.ts"):
        needed |= set(re.findall(r'\$(?:<[^>]+>)?\("([A-Za-z]+)"\)', f.read_text()))
    # elements the checkout, cart and toasts create or fill are in the shared pages; check each page
    pages = {"/": client.get("/").text, "/product/p1": client.get("/product/p1").text}
    for url, html in pages.items():
        missing = sorted(i for i in needed if f'id="{i}"' not in html)
        assert not missing, f"{url} is missing elements the script needs: {missing}"


def test_the_homepage_has_no_duplicate_element_ids(client):
    """A duplicate id breaks label-for, the script's lookups and the HTMX targets. It happened once
    when the toolbar and the swapped-in grid each carried a result count."""
    import collections

    h = client.get("/").text
    ids = re.findall(r'(?<![-\w])id="([^"]+)"', h)
    dupes = sorted(i for i, n in collections.Counter(ids).items() if n > 1)
    assert not dupes, f"duplicate element ids: {dupes}"


def test_the_catalogue_carries_its_own_working_filters_on_phones(client):
    """The header search is a desktop panel, so the catalogue must offer real search, sort and a
    price range at phone and tablet widths, wired to the same grid."""
    h = client.get("/").text
    for element in ("mFilters", "mSearch", "mSort", "mMin", "mMax", "mFav"):
        assert f'id="{element}"' in h, element
    form = re.search(r'<form[^>]*id="mFilters"[^>]*>', h).group(0)
    assert 'hx-get="/ui/products"' in form
    assert 'hx-target="#catalog"' in form
    assert 'hx-include="#mFilters"' in form
    assert 'name="q"' in h and 'name="sort"' in h


def test_the_product_page_offers_a_real_quantity_control(client):
    h = client.get("/product/p1").text
    for element in ("pdpQty", "pdpQtyInput", "pdpQtyMinus", "pdpQtyPlus"):
        assert f'id="{element}"' in h, element
    field = re.search(r'<input id="pdpQtyInput"[^>]*>', h).group(0)
    assert 'min="1"' in field and 'max="99"' in field and 'value="1"' in field
    assert 'aria-label="Quantity for' in field


def test_the_product_page_states_only_real_delivery_and_payment_facts(client):
    from app import config

    h = client.get("/product/p1").text
    assert f"Free delivery on goods up to ₦{config.FREE_DELIVERY_UP_TO:,}" in h
    assert "Delivery from" not in h, "the old 'Delivery from' claim must stay gone"
    # The product page's own assurance panel advertises the transfer only while a bank account
    # is really configured. (The hidden checkout panel explains both methods; it is never shown
    # for a method the store cannot accept.)
    from app import db

    panel = re.search(r'<div class="pdp-assure">.*?</div>\s*</div>', h, re.S).group(0)
    assert "bank transfer" in panel.lower()
    run(db.set_setting("bank_details", {}))
    after = re.search(
        r'<div class="pdp-assure">.*?</div>\s*</div>', client.get("/product/p1").text, re.S
    ).group(0)
    assert "bank transfer" not in after.lower()


def test_the_committed_bundle_has_cart_quantity_controls(client):
    js = client.get("/static/js/main.js").text
    assert "line-qty" in js, "the cart drawer builds a quantity control per line"
    assert "Increase" in js and "Decrease" in js
    assert "pdpQtyInput" in js, "adding from the product page reads the chosen quantity"


def _one_in(cat):
    """A real product from a real category, so the test does not depend on a hardcoded id."""
    from app import catalogue

    return next(p for p in run(catalogue.all_products()) if p["cat"] == cat)


def _homepage_shows(html, pid):
    """True when the homepage carries a card or a link for that product."""
    return f'data-product-id="{pid}"' in html or f'href="/product/{pid}"' in html


def _assert_shelf_skips(cat, client, monkeypatch, section, label):
    from app import catalogue

    real = run(catalogue.all_products())
    target = next(p for p in real if p["cat"] == cat)
    hidden = {**target, "active": False}

    async def all_products(include_inactive: bool = False):
        return [hidden if p["id"] == target["id"] else p for p in real]

    monkeypatch.setattr(catalogue, "all_products", all_products)
    h = client.get("/").text
    assert not _homepage_shows(h, target["id"]), f"an inactive {label} must leave the homepage"
    # The shelf is not emptied: its other real products still fill it.
    others = [q for q in real if q["cat"] == cat and q["id"] != target["id"]]
    if others:
        assert f'id="{section}"' in h
        assert any(_homepage_shows(h, q["id"]) for q in others)


def test_an_inactive_bakery_product_never_reaches_the_homepage(client, monkeypatch):
    """The route must filter inactive products itself, not rely on the store to do it."""
    _assert_shelf_skips("Bakery", client, monkeypatch, "bakery", "bakery product")


def test_an_inactive_drinks_product_never_reaches_the_homepage(client, monkeypatch):
    _assert_shelf_skips("Drinks & Dairy", client, monkeypatch, "drinks", "drink")


def test_an_inactive_foodstuff_product_never_reaches_the_homepage(client, monkeypatch):
    _assert_shelf_skips("Foodstuff", client, monkeypatch, "groceries", "grocery")


def test_an_inactive_product_page_is_a_404_so_no_homepage_card_can_link_to_it(client):
    """The real, end-to-end version: hide a product for real and the homepage loses it while its
    page answers 404."""
    for cat in ("Bakery", "Drinks & Dairy", "Foodstuff"):
        p = _one_in(cat)
        assert _homepage_shows(client.get("/").text, p["id"]), f"{p['name']} starts on the homepage"
        edit(p["id"], active=False)
        assert not _homepage_shows(client.get("/").text, p["id"])
        assert client.get(f"/product/{p['id']}").status_code == 404


def test_bulk_and_hero_picks_follow_the_same_visibility_rule(client):
    """Bulk sizes and the hero cluster use the same rule as every other homepage shelf: only
    products a shopper can buy. The catalogue grid keeps its own policy, where a sold-out item
    stays listed and marked out of stock."""
    from app import catalogue

    visible = [p for p in run(catalogue.all_products()) if p.get("active", True)]
    multi = [p for p in visible if len(p.get("options") or []) > 1]
    assert len(multi) >= 2, "the catalogue needs two multi-size products for this test"
    hidden, sold_out = multi[0], multi[1]
    edit(hidden["id"], active=False)
    edit(sold_out["id"], stock=0)

    h = client.get("/").text
    for p in (hidden, sold_out):
        assert not _homepage_shows(h, p["id"]), f"{p['name']} must not be promoted on the homepage"
        hero = h.split('class="hero-stage"')[1].split("</section>")[0]
        assert f'/product/{p["id"]}"' not in hero, "the hero cluster must not link to it either"

    grid = client.get("/ui/products?cat=All").text
    assert f'data-product-id="{sold_out["id"]}"' in grid, "sold out stays browsable in the grid"
    assert "Out of stock" in grid
    assert f'data-product-id="{hidden["id"]}"' not in grid, "an inactive product leaves the grid"

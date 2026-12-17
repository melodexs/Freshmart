"""The live product catalogue.

Products live in the database so the admin can change them. products.py is only the
starter list, copied in once when the database has no products at all. After that the
database is the truth, and a restart never overwrites an admin's edits.
"""

from __future__ import annotations

from . import config, db, products

DEFAULT_DELIVERY_FEE = products.DELIVERY_FEE


async def seed_if_empty() -> int:
    """Copy the starter products in, but only into an empty catalogue. Returns how many."""
    if await db.count_products() > 0:
        return 0
    for i, p in enumerate(products.PRODUCTS):
        await db.save_product({**p, "sort": i, "active": True, "stock": None})
    return len(products.PRODUCTS)


async def all_products(include_inactive: bool = False) -> list[dict]:
    return await db.list_products(include_inactive)


async def categories() -> list[str]:
    """Category names in the order products first use them, active products only."""
    return list(dict.fromkeys(p["cat"] for p in await db.list_products()))


PACK_ORDER = ("Plastic", "Bottle", "Can")


def _priced(option: dict) -> bool:
    """A size is sellable only when it carries a real price. Zero or missing is not a price."""
    price = option.get("price")
    return isinstance(price, (int, float)) and not isinstance(price, bool) and price > 0


def is_priced(product: dict) -> bool:
    """Whether any size of this product can be bought at all.

    A drink can be listed before its prices are confirmed, so the shop can show it is coming. It
    is then visible, has no price, and cannot be added to a cart or ordered.
    """
    return any(_priced(o) for o in product.get("options") or [])


def packs(product: dict) -> list[str]:
    """Every packaging this product offers, in the order the shop lists it.

    The packaging slots say which packagings the shop offers, so a packaging can be listed
    before it has a price or a size. A packaging named by a size is always offered too, so a
    missing slot can never hide a size that has a price. Products with neither return an empty
    list and keep the plain size selector.
    """
    offered = set(product.get("packImages") or {})
    for option in product.get("options") or []:
        pack = option.get("pack")
        if pack:
            offered.add(pack)
    known = [pk for pk in PACK_ORDER if pk in offered]
    return known + sorted(offered.difference(PACK_ORDER))


def pack_rows(product: dict) -> list[dict]:
    """Each packaging with its photo slot and whether a customer can buy it yet.

    A packaging is on sale only when at least one of its sizes has a real price and a label. A
    packaging the shop lists but has not priced yet is returned with onSale false, so the page
    can show it as coming rather than offering a purchase with nothing behind it.
    """
    slots = product.get("packImages") or {}
    rows = []
    for pack in packs(product):
        sizes = [o for o in product.get("options") or [] if o.get("pack") == pack]
        rows.append(
            {
                "name": pack,
                "image": slots.get(pack) or "",
                "onSale": any(_priced(o) and (o.get("label") or "").strip() for o in sizes),
            }
        )
    return rows


async def find_option(product_id, option_index):
    """Same contract as products.find_option, but against the live catalogue.

    Inactive products cannot be bought. Returns (product, option) or None.
    """
    if not isinstance(product_id, str):
        return None
    product = await db.get_product(product_id)
    if product is None or not product.get("active", True):
        return None
    if not isinstance(option_index, int) or isinstance(option_index, bool):
        return None
    if option_index < 0 or option_index >= len(product["options"]):
        return None
    if not _priced(product["options"][option_index]):
        return None  # listed but not priced yet: nothing to charge, so it cannot be bought
    return product, product["options"][option_index]


def fee_for_subtotal(area_fee: int, subtotal: int) -> int:
    """The delivery fee for a basket: free at or below the threshold, the area fee above it.

    The comparison is strict (``>``), so a basket of exactly the threshold is still delivered
    free, and it looks at the goods only, never at the final total or the discount.
    """
    return area_fee if subtotal > config.FREE_DELIVERY_UP_TO else 0


async def delivery_fee() -> int:
    """The delivery fee the admin has set, or the default when none is set."""
    v = await db.get_setting("delivery_fee")
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else DEFAULT_DELIVERY_FEE


async def log_stock(
    product_id: str, change: int, after, reason: str, actor: str, order_id: str | None = None
) -> None:
    """Record why stock changed. A logging problem must never stop a sale or a cancellation."""
    if change == 0:
        return
    try:
        await db.add_stock_move(
            {
                "productId": product_id,
                "change": change,
                "after": after,
                "reason": reason,
                "orderId": order_id,
                "actor": actor,
            }
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger("ogs").exception("could not record a stock movement")


async def restock_order(
    order: dict, reason: str = "Order cancelled", actor: str = "customer"
) -> None:
    """Put an order's items back on the shelf and give back its discount use.

    Every way an order can be cancelled goes through here.
    """
    for line in order.get("items", []):
        pid, qty = line.get("productId"), line.get("qty")
        if isinstance(pid, str) and isinstance(qty, int) and qty > 0:
            after = await db.adjust_stock(pid, qty)
            if after is not None:
                await log_stock(pid, qty, after, reason, actor, order.get("id"))
    if order.get("id"):
        await db.release_discount(order["id"])


MAX_BANK_ACCOUNTS = 3
_ACCT_KEYS = ("bank", "accountName", "accountNumber")


def _clean_accounts(d: object) -> list[dict]:
    """The saved accounts as a clean list. Older saves held one account as top-level fields."""
    if not isinstance(d, dict):
        return []
    raw = d.get("accounts")
    items = raw if isinstance(raw, list) else [d]
    out = []
    for a in items[:MAX_BANK_ACCOUNTS]:
        if not isinstance(a, dict):
            continue
        acct = {k: str(a.get(k) or "") for k in _ACCT_KEYS}
        if all(acct.values()):
            out.append(acct)
    return out


async def bank_details() -> dict:
    """The store's real bank accounts, set by the admin. Empty until the owner enters them.

    `accounts` lists every complete account (up to three). The top-level bank, accountName and
    accountNumber are the first account, so older code and saved orders keep working. Nothing here
    is ever invented: with no account set, checkout offers no transfer option.
    """
    accounts = _clean_accounts(await db.get_setting("bank_details"))
    first = accounts[0] if accounts else dict.fromkeys(_ACCT_KEYS, "")
    return {**first, "accounts": accounts, "ready": bool(accounts)}


DEFAULT_AREA = "Otukpo"


async def delivery_areas() -> list[dict]:
    """Areas the store delivers to, each with its own fee. Falls back to one area at the default fee.

    The admin edits this list. A fee here always wins over the browser: orders look the fee up
    by area name on the server.
    """
    raw = await db.get_setting("delivery_areas")
    areas = []
    if isinstance(raw, list):
        for a in raw:
            if not isinstance(a, dict):
                continue
            name = str(a.get("name") or "").strip()
            fee = a.get("fee")
            eta = " ".join(str(a.get("eta") or "").split())[:40]
            if name and isinstance(fee, int) and not isinstance(fee, bool) and fee >= 0:
                areas.append({"name": name, "fee": fee, "eta": eta})
    if not areas:
        areas = [{"name": DEFAULT_AREA, "fee": await delivery_fee(), "eta": ""}]
    return areas


async def fee_for_area(name) -> int | None:
    """The fee for a named area, or None when the store does not deliver there."""
    if not isinstance(name, str):
        return None
    for a in await delivery_areas():
        if a["name"].lower() == name.strip().lower():
            return a["fee"]
    return None


async def eta_for_area(name) -> str:
    """The delivery time the store promises for an area, or "" when none has been set.

    Never guessed: an area without an estimate shows no estimate.
    """
    if not isinstance(name, str):
        return ""
    for a in await delivery_areas():
        if a["name"].lower() == name.strip().lower():
            return a.get("eta", "")
    return ""


def from_price(p: dict) -> int | None:
    """The smallest priced size: the 'from' price shoppers see first.

    A drink listed before its prices are confirmed has no priced size, so it sorts as no price
    at all rather than pretending to be free.
    """
    prices = [o["price"] for o in p["options"] if _priced(o)]
    return min(prices) if prices else None


def discount_percent(p: dict, index: int = 0) -> int | None:
    """Whole-number percent off for a size, when the admin set an old price. Otherwise None."""
    was = (p.get("comparePrices") or [None] * len(p["options"]))[index : index + 1]
    was = was[0] if was else None
    option = (p.get("options") or [])[index] if index < len(p.get("options") or []) else {}
    now = option.get("price")
    if not isinstance(now, (int, float)) or isinstance(now, bool) or now <= 0:
        return None  # no confirmed price, so there is no percentage off to show
    if isinstance(was, int) and was > now:
        return round((was - now) * 100 / was)
    return None


def on_offer(p: dict) -> bool:
    return any(discount_percent(p, i) for i in range(len(p["options"])))


def in_stock(p: dict) -> bool:
    return p.get("stock") is None or p["stock"] > 0


def matches_search(p: dict, words: list[str]) -> bool:
    """Every word typed must appear in the name, category, subcategory or brand.

    So "ariel soap" finds Ariel soap and not every soap, and "foodstuff rice" narrows within a category.
    """
    hay = " ".join((p["name"], p["cat"], p.get("sub", ""), p.get("brand", ""))).lower()
    return all(w in hay for w in words)


def subcategories(products: list[dict]) -> dict[str, list[str]]:
    """{category: [subcategories that real products use]}. Empty until the admin fills any in."""
    out: dict[str, list[str]] = {}
    for p in products:
        sub = p.get("sub", "")
        if sub:
            subs = out.setdefault(p["cat"], [])
            if sub not in subs:
                subs.append(sub)
    return {c: sorted(v, key=str.lower) for c, v in out.items()}


def brands(products: list[dict]) -> list[str]:
    return sorted({p["brand"] for p in products if p.get("brand")}, key=str.lower)


async def shelf(
    *,
    cat: str = "All",
    sub: str = "",
    brand: str = "",
    q: str = "",
    sort: str = "default",
    section: str = "",
    min_price: int | None = None,
    max_price: int | None = None,
    only_ids: list[str] | None = None,
    limit: int | None = None,
) -> list[dict]:
    """The one place that decides which products show, and in what order.

    section: "best" (most ordered), "new" (newest first), "offers" (discounted), "featured".
    Price filters compare against the 'from' price. Sold-out products sort last.
    """
    words = q.strip().lower()[:60].split()[:6]
    items = []
    for p in await db.list_products():
        if cat != "All" and p["cat"] != cat:
            continue
        if sub and p.get("sub", "") != sub:
            continue
        if brand and p.get("brand", "") != brand:
            continue
        if words and not matches_search(p, words):
            continue
        price = from_price(p)
        # A drink with no confirmed price is left out of a price-filtered view, never treated as
        # free, and it still sorts last rather than crashing a price sort.
        if min_price is not None and (price is None or price < min_price):
            continue
        if max_price is not None and (price is None or price > max_price):
            continue
        if only_ids is not None and p["id"] not in only_ids:
            continue
        if section == "offers" and not on_offer(p):
            continue
        if section == "featured" and not p.get("featured"):
            continue
        items.append(p)
    pop = await db.popularity() if (sort == "popular" or section == "best") else {}
    if section == "best":
        items = [p for p in items if pop.get(p["id"], 0) > 0]
        items.sort(key=lambda p: -pop[p["id"]])
    elif section == "new":
        items.sort(key=lambda p: -p.get("sort", 0))
    elif sort == "popular":
        items.sort(key=lambda p: (-pop.get(p["id"], 0), p.get("sort", 0)))
    elif sort == "price-asc":
        items.sort(key=lambda p: (from_price(p) is None, from_price(p) or 0))
    elif sort == "price-desc":
        items.sort(key=lambda p: (from_price(p) is not None, from_price(p) or 0), reverse=True)
    elif sort == "name":
        items.sort(key=lambda p: p["name"].lower())
    items.sort(key=lambda p: not in_stock(p))  # stable: sold-out products go last
    return items[:limit] if limit else items


async def related(product: dict, limit: int = 4) -> list[dict]:
    """Other products from the same category, falling back to anything else."""
    same = [
        p
        for p in await db.list_products()
        if p["cat"] == product["cat"] and p["id"] != product["id"]
    ]
    return [p for p in same if in_stock(p)][:limit]

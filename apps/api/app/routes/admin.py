"""Admin JSON API. Every route needs the staff session (same login as the order feed).

Mounted under /api/store/admin so the existing staff cookie (scoped to /api/store) covers it.
All input is validated here; nothing from the browser is trusted.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .. import (
    auth,
    catalogue,
    db,
    discounts,
    images,
    notifications,
    order_status,
    payments,
    social,
)
from .products import with_photo

MEDIA_RE = re.compile(r"/media/im[0-9a-f]{16}")

router = APIRouter(dependencies=[Depends(auth.require_active_staff)])

MAX_PRICE = 10_000_000
MAX_OPTIONS = 12
# The packaging a drink can come in. Anything else is a typo, not a variant.
PACKS = ("Bottle", "Plastic", "Can")
LOW_STOCK = 5
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


def err(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


async def body_of(request: Request) -> dict:
    try:
        b = await request.json()
    except Exception:
        return {}
    return b if isinstance(b, dict) else {}


def clean_int(v, lo: int, hi: int) -> int | None:
    """A whole number within [lo, hi], or None. Rejects bools, floats with decimals and junk."""
    if isinstance(v, bool):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, str) and v.strip().lstrip("-").isdigit():
        v = int(v.strip())
    if not isinstance(v, int) or v < lo or v > hi:
        return None
    return v


def clean_text(v, limit: int) -> str:
    return " ".join(str(v or "").split())[:limit] if isinstance(v, str) else ""


def clean_photo(value) -> str | None:
    """An uploaded photo path or an https link, or "" for no photo. None means it is not one."""
    path = clean_text(value, 300)
    if not path:
        return ""
    if (
        MEDIA_RE.fullmatch(path)
        or path.startswith("/static/products/")
        or path.startswith("https://")
    ):
        return path
    return None


def parse_pack_images(b: dict, existing: dict | None) -> tuple[dict[str, str] | None, str | None]:
    """One photo slot per packaging the shop offers, and the list of those packagings.

    The slots double as the packaging list: a packaging with a slot is offered to customers,
    and it keeps that slot whether or not a photo has been uploaded yet. A key sent by the form
    sets that slot; a key left out keeps whatever is stored, the same way the product photo
    behaves, so an older form or a script can never wipe a packaging photo or a packaging it
    did not know about.
    """
    raw = b.get("packImages")
    stored = (existing or {}).get("packImages") or {}
    if raw is None:
        return {pack: clean_text(stored.get(pack), 300) for pack in PACKS if pack in stored}, None
    if not isinstance(raw, dict):
        return None, "Packaging photos must be one entry per packaging."
    unknown = [k for k in raw if k not in PACKS]
    if unknown:
        return None, f"Unknown packaging {unknown[0]}. Use Bottle, Plastic or Can."
    out: dict[str, str] = {}
    for pack in PACKS:
        if pack not in raw and pack not in stored:
            continue
        value = clean_photo(raw.get(pack, stored.get(pack, "")))
        if value is None:
            return None, f"The {pack} photo must be an uploaded photo or an https link."
        out[pack] = value
    return out, None


def _slots_for_options(slots: dict[str, str] | None, options: list[dict]) -> dict[str, str]:
    """Every packaging a size names keeps a slot, even if the form left it out."""
    out = dict(slots or {})
    for option in options:
        pack = option.get("pack")
        if pack and pack not in out:
            out[pack] = ""
    return out


def parse_product(b: dict, existing: dict | None) -> tuple[dict | None, str | None]:
    """Validate a product from the admin form. Returns (product, None) or (None, message)."""
    name = clean_text(b.get("name"), 80)
    cat = clean_text(b.get("cat"), 40)
    if not name:
        return None, "Please give the product a name."
    if not cat:
        return None, "Please choose a category."
    raw_opts = b.get("options")
    if not isinstance(raw_opts, list) or not 1 <= len(raw_opts) <= MAX_OPTIONS:
        return None, f"Add between 1 and {MAX_OPTIONS} sizes."
    options, compare = [], []
    for o in raw_opts:
        if not isinstance(o, dict):
            return None, "Each size needs a label."
        label = clean_text(o.get("label"), 40)
        if not label:
            return None, "Each size needs a label."
        # A size can be listed before its price is confirmed. It then carries no price at all,
        # so it cannot be bought: the shop shows it as coming and the order API refuses it.
        raw_price = o.get("price")
        if raw_price in (None, ""):
            price = None
        else:
            price = clean_int(raw_price, 1, MAX_PRICE)
            if price is None:
                return None, f"The price for {label} must be a whole number in naira, or blank."
        was = o.get("was")
        was_n = None if was in (None, "", 0) else clean_int(was, 1, MAX_PRICE)
        if was not in (None, "", 0):
            if price is None:
                return None, f"{label} has no price yet, so it cannot have an old price."
            if was_n is None or was_n <= price:
                return None, f"The old price for {label} must be higher than its current price."
        option = {"label": label} if price is None else {"label": label, "price": price}
        pack = clean_text(o.get("pack"), 20)
        if pack and pack not in PACKS:
            return None, f"Packaging for {label} must be Bottle, Plastic or Can, or left empty."
        if pack:
            option["pack"] = pack
        option_image = clean_text(o.get("image"), 300)
        if option_image and not (
            MEDIA_RE.fullmatch(option_image)
            or option_image.startswith("/static/products/")
            or option_image.startswith("https://")
        ):
            return None, f"The photo for {label} must be an uploaded photo or an https link."
        if option_image:
            option["image"] = option_image
        options.append(option)
        compare.append(was_n)
    stock_raw = b.get("stock")
    stock = None if stock_raw in (None, "") else clean_int(stock_raw, 0, 1_000_000)
    if stock_raw not in (None, "") and stock is None:
        return None, "Stock must be a whole number, or left empty to not track it."
    # An update that does not mention the photo keeps the one already on the product, so a
    # script or an older form can never wipe it by accident.
    if b.get("image") is None and existing:
        image = existing.get("image", "")
    else:
        image = clean_text(b.get("image"), 300)
    if image and not (
        MEDIA_RE.fullmatch(image)
        or image.startswith("/static/products/")
        or image.startswith("https://")
    ):
        return None, "The image must be an uploaded photo or an https link."
    pack_images, pack_error = parse_pack_images(b, existing)
    if pack_error:
        return None, pack_error
    pid = existing["id"] if existing else clean_text(b.get("id"), 40).lower()
    if not existing and not ID_RE.match(pid):
        return None, "The product code can use letters, numbers, - and _ only."
    return {
        "id": pid,
        "name": name,
        "cat": cat,
        "sub": clean_text(b.get("sub"), 40),
        "brand": clean_text(b.get("brand"), 40),
        "emoji": clean_text(b.get("emoji"), 8),
        "description": clean_text(b.get("description"), 600),
        "image": image,
        "packImages": _slots_for_options(pack_images, options),
        "options": options,
        "comparePrices": compare,
        "stock": stock,
        "active": bool(b.get("active", True)),
        "featured": bool(b.get("featured", False)),
        "sort": clean_int(b.get("sort"), 0, 100000) or (existing or {}).get("sort", 0),
    }, None


@router.get("/products")
async def products():
    return {"products": with_photo(await catalogue.all_products(include_inactive=True))}


@router.post("/products")
async def create_product(request: Request):
    p, problem = parse_product(await body_of(request), None)
    if problem:
        return err(400, problem)
    if await db.get_product(p["id"]):
        return err(409, "A product with that code already exists.")
    await db.save_product(p)
    if p["stock"]:
        await catalogue.log_stock(
            p["id"], p["stock"], p["stock"], "New product added", auth.actor_name(request)
        )
    return {"product": p}


@router.put("/products/{product_id}")
async def update_product(product_id: str, request: Request):
    existing = await db.get_product(product_id)
    if not existing:
        return err(404, "That product does not exist.")
    p, problem = parse_product(await body_of(request), existing)
    if problem:
        return err(400, problem)
    await db.save_product(p)
    if p["stock"] != existing.get("stock") and p["stock"] is not None:
        was = existing.get("stock")
        change = p["stock"] if was is None else p["stock"] - was
        reason = "Stock tracking started" if was is None else "Stock edited by admin"
        await catalogue.log_stock(product_id, change, p["stock"], reason, auth.actor_name(request))
    return {"product": p}


@router.delete("/products/{product_id}")
async def remove_product(product_id: str):
    """Hide instead of delete when the product has been ordered, so old orders stay readable."""
    if not await db.get_product(product_id):
        return err(404, "That product does not exist.")
    orders = await db.get_all_orders()
    if any(i.get("productId") == product_id for o in orders for i in o["items"]):
        p = await db.get_product(product_id)
        p["active"] = False
        await db.save_product(p)
        return {"deleted": False, "hidden": True}
    await db.delete_product(product_id)
    return {"deleted": True, "hidden": False}


@router.post("/products/{product_id}/stock")
async def set_stock(product_id: str, request: Request):
    p = await db.get_product(product_id)
    if not p:
        return err(404, "That product does not exist.")
    b = await body_of(request)
    n = clean_int(b.get("stock"), 0, 1_000_000)
    if n is None:
        return err(400, "Stock must be a whole number from 0 up.")
    before = p.get("stock")
    p["stock"] = n
    await db.save_product(p)
    if before is None:
        await catalogue.log_stock(
            product_id, n, n, "Stock tracking started", auth.actor_name(request)
        )
    else:
        await catalogue.log_stock(
            product_id, n - before, n, "Stock corrected by admin", auth.actor_name(request)
        )
    return {"product": p}


@router.get("/stock-history")
async def stock_history(product: str | None = None, limit: int = 100):
    return {"moves": await db.list_stock_moves(product, max(1, min(limit, 500)))}


@router.get("/settings")
async def get_settings():
    return {
        "deliveryFee": await catalogue.delivery_fee(),
        "storeName": await db.get_setting("store_name", "Okwui's Grocery Store (OGS)"),
        "whatsapp": await db.get_setting("whatsapp", ""),
        "contactPhone": await db.get_setting("contact_phone", ""),
        "banner": await db.get_setting("banner", ""),
        "bank": await catalogue.bank_details(),
        "monnifyOffered": (await db.get_setting("monnify_offered", True)) is not False,
        "areas": await catalogue.delivery_areas(),
        "social": {
            k: v
            for k, v in (await db.get_setting("social", {}) or {}).items()
            if k in social.NETWORKS
        },
        "socialNetworks": {k: v[0] for k, v in social.NETWORKS.items()},
    }


@router.put("/settings")
async def put_settings(request: Request):
    b = await body_of(request)
    if "deliveryFee" in b:
        fee = clean_int(b["deliveryFee"], 0, 100_000)
        if fee is None:
            return err(400, "The delivery fee must be a whole number of naira from 0 to 100,000.")
        await db.set_setting("delivery_fee", fee)
    for key, setting, limit in (
        ("storeName", "store_name", 80),
        ("banner", "banner", 200),
    ):
        if key in b:
            await db.set_setting(setting, clean_text(b[key], limit))
    if "areas" in b:
        raw_areas = b["areas"]
        if not isinstance(raw_areas, list) or not 1 <= len(raw_areas) <= 40:
            return err(400, "Add between 1 and 40 delivery areas.")
        areas, seen = [], set()
        for a in raw_areas:
            name = clean_text(a.get("name") if isinstance(a, dict) else None, 60)
            fee = clean_int(a.get("fee") if isinstance(a, dict) else None, 0, 100_000)
            if not name or fee is None:
                return err(
                    400, "Each delivery area needs a name and a fee from 0 to 100,000 naira."
                )
            if name.lower() in seen:
                return err(400, f"The area '{name}' is listed twice.")
            seen.add(name.lower())
            eta = clean_text(a.get("eta"), 40)
            areas.append({"name": name, "fee": fee, "eta": eta})
        await db.set_setting("delivery_areas", areas)
        await db.add_audit(
            auth.actor_name(request), "delivery_areas_changed", "settings", {"areas": areas}
        )
    if "monnifyOffered" in b:
        offered = b["monnifyOffered"]
        if not isinstance(offered, bool):
            return err(400, "monnifyOffered must be true or false.")
        await db.set_setting("monnify_offered", offered)
        await db.add_audit(
            auth.actor_name(request), "monnify_offered_changed", "settings", {"offered": offered}
        )
    if "bank" in b:
        # One account (the old shape) or a list of up to three. Each needs all three fields.
        raw = b["bank"]
        items = raw.get("accounts") if isinstance(raw, dict) and "accounts" in raw else [raw]
        if not isinstance(items, list):
            return err(400, "Bank accounts must be a list.")
        accounts = []
        for it in items:
            it = it if isinstance(it, dict) else {}
            bank = clean_text(it.get("bank"), 60)
            name = clean_text(it.get("accountName"), 80)
            number = re.sub(r"\s", "", clean_text(it.get("accountNumber"), 20))
            if not (bank or name or number):
                continue  # an empty row is simply dropped
            if not (bank and name and number):
                return err(
                    400,
                    "Enter the bank, account name and account number together, or clear all three.",
                )
            if not re.fullmatch(r"\d{10}", number):
                return err(400, "A Nigerian account number has exactly 10 digits.")
            accounts.append({"bank": bank, "accountName": name, "accountNumber": number})
        if len(accounts) > catalogue.MAX_BANK_ACCOUNTS:
            return err(400, f"You can list up to {catalogue.MAX_BANK_ACCOUNTS} bank accounts.")
        seen = set()
        for a_ in accounts:
            key = (a_["bank"].lower(), a_["accountNumber"])
            if key in seen:
                return err(400, f"{a_['bank']} {a_['accountNumber']} is listed twice.")
            seen.add(key)
        await db.set_setting("bank_details", {"accounts": accounts})
        await db.add_audit(
            auth.actor_name(request),
            "bank_details_changed",
            "settings",
            {
                "accounts": [
                    {"bank": x["bank"], "accountNumberEnding": x["accountNumber"][-4:]}
                    for x in accounts
                ]
            },
        )
    if "social" in b:
        raw = b["social"] if isinstance(b["social"], dict) else {}
        links = {}
        for net in social.NETWORKS:
            if net not in raw:
                continue
            url = social.clean_social(net, raw[net])
            if url is None:
                return err(
                    400,
                    f"That is not a valid {social.NETWORKS[net][0]} link. Paste the full https address of your page.",
                )
            links[net] = url
        current = await db.get_setting("social", {}) or {}
        await db.set_setting("social", {**current, **links})
        await db.add_audit(
            auth.actor_name(request),
            "social_links_changed",
            "settings",
            {"networks": sorted(links)},
        )
    for key, setting in (("whatsapp", "whatsapp"), ("contactPhone", "contact_phone")):
        if key in b:
            from ..phone import normalise

            raw = clean_text(b[key], 30)
            if raw and normalise(raw) is None:
                return err(400, "Please enter a valid Nigerian mobile number, like 0801 234 5678.")
            await db.set_setting(setting, normalise(raw) if raw else "")
    return await get_settings()


@router.get("/overview")
async def overview():
    orders = await db.get_all_orders()
    # Unpaid pay-ahead orders are not revenue yet, and cancelled ones never are.
    live = [
        o
        for o in orders
        if o["status"] not in (order_status.CANCELLED, order_status.AWAITING_PAYMENT)
    ]
    now = datetime.now(UTC)
    today = now.date().isoformat()

    def day(o):
        return o["date"][:10]

    products = await catalogue.all_products(include_inactive=True)
    by_day = {}
    for i in range(6, -1, -1):
        d = (now - timedelta(days=i)).date().isoformat()
        by_day[d] = {"date": d, "orders": 0, "revenue": 0}
    for o in live:
        if day(o) in by_day:
            by_day[day(o)]["orders"] += 1
            by_day[day(o)]["revenue"] += o["total"]
    counts: dict[str, int] = {}
    for o in orders:
        counts[o["status"]] = counts.get(o["status"], 0) + 1
    low = [
        {"id": p["id"], "name": p["name"], "stock": p["stock"]}
        for p in products
        if p["active"] and p["stock"] is not None and p["stock"] <= LOW_STOCK
    ]
    return {
        "revenue": sum(o["total"] for o in live),
        "todaySales": sum(o["total"] for o in live if day(o) == today),
        "totalOrders": len(orders),
        "pendingOrders": sum(
            1
            for o in orders
            if o["status"]
            in (
                order_status.AWAITING_PAYMENT,
                order_status.PAID,
                order_status.AWAITING,
                order_status.PREPARING,
            )
        ),
        "completedOrders": counts.get(order_status.DELIVERED, 0),
        "customers": len({o["user"] for o in orders}),
        "products": len(products),
        "lowStock": low,
        "statusCounts": counts,
        "last7Days": list(by_day.values()),
        "recent": [
            {"id": o["id"], "total": o["total"], "status": o["status"], "date": o["date"]}
            for o in orders[:8]
        ],
    }


@router.get("/orders")
async def orders(q: str = "", status: str = ""):
    items = await db.get_all_orders()
    q = q.strip().lower()[:60]
    if status:
        items = [o for o in items if o["status"] == status]
    if q:
        items = [
            o for o in items if q in o["id"].lower() or q in o["phone"] or q in o["user"].lower()
        ]
    return {"orders": items[:200], "statuses": order_status.ALL}


@router.post("/orders/{order_id}/status")
async def set_order_status(order_id: str, request: Request):
    o = await db.get_order(order_id)
    if not o:
        return err(404, "That order does not exist.")
    new = clean_text((await body_of(request)).get("status"), 80)
    if new not in order_status.staff_options(o["status"]):
        return err(409, f"An order that is '{o['status']}' cannot move to '{new}'.")
    # Money first: an unresolved discrepancy blocks fulfilment here, not just in the admin UI.
    if order_status.is_fulfilment(new) and payments.has_open_discrepancy(o):
        return err(
            409,
            "This order has an unresolved payment discrepancy. Resolve it before moving the "
            "order forward.",
        )
    ok = await db.update_order_status(order_id, new, allowed_from=[o["status"]])
    if not ok:
        return err(409, "That order was just changed by someone else. Please refresh.")
    await db.add_audit(
        auth.actor_name(request), "status_changed", order_id, {"from": o["status"], "to": new}
    )
    if new == order_status.CANCELLED:
        await catalogue.restock_order(
            o, "Order cancelled by admin", auth.actor_name(request)
        )  # gives the reserved stock back
    return {"order": await db.get_order(order_id)}


@router.post("/orders/{order_id}/resolve-payment")
async def resolve_payment(order_id: str, request: Request):
    """Close a payment discrepancy once a human has actually dealt with it.

    An overpaid order carries needsReconciliation and cannot move forward until someone says how
    the excess was handled, so money received twice is never quietly absorbed.
    """
    o = await db.get_order(order_id)
    if not o:
        return err(404, "That order does not exist.")
    detail = o.get("paymentDetail") or {}
    issues = [i for i in (detail.get("reconciliationIssues") or []) if isinstance(i, dict)]
    open_issues = payments.open_issues(o)
    if not open_issues:
        return err(409, "This order has no payment discrepancy to resolve.")
    if not issues:
        # Flagged by the earlier single-slot code: adopt it into the list so it can be closed.
        issues = [dict(i) for i in open_issues]
    b = await body_of(request)
    note = clean_text(b.get("note"), 200)
    if not note:
        return err(400, "Say how the discrepancy was handled, so the record is complete.")
    wanted = clean_text(b.get("issueId"), 60)
    target = open_issues[0]
    if wanted:
        match = next((i for i in open_issues if str(i.get("id") or "") == wanted), None)
        if match is None:
            return err(404, "That discrepancy is not open on this order.")
        target = match
    who = auth.actor_name(request)
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    resolved = {
        **target,
        "resolved": True,
        "resolvedAt": now,
        "resolvedBy": who,
        "resolutionNote": note,
    }
    updated = [
        resolved if str(i.get("id") or "") == str(target.get("id") or "") else i for i in issues
    ]
    remaining = [i for i in updated if not i.get("resolved")]
    await db.merge_payment_detail(
        order_id,
        {
            "reconciliationIssues": updated,
            "needsReconciliation": remaining[0] if remaining else None,
            "reconciliationResolved": {
                "by": who,
                "at": now,
                "note": note,
                "was": target,
            },
        },
    )
    await db.add_audit(
        who,
        "payment_discrepancy_resolved",
        order_id,
        {
            "issueId": target.get("id"),
            "reason": target.get("reason"),
            "overpaidBy": target.get("overpaidBy"),
            "amountPaid": target.get("amountPaid"),
            "orderTotal": target.get("orderTotal"),
            "note": note,
            "stillOpen": len(remaining),
        },
    )
    return {"order": await db.get_order(order_id), "openIssues": len(remaining)}


PAY_METHODS = {"bank transfer", "ussd", "cash", "pos", "other"}


@router.post("/orders/{order_id}/confirm-payment")
async def confirm_payment(order_id: str, request: Request):
    """Mark a pay-ahead order as paid, once, with a permanent record of who and how much.

    Only an order that is still "Awaiting payment" can be confirmed. The amount received must be
    entered and must match the order total, so a typo cannot quietly mark an order paid.
    """
    o = await db.get_order(order_id)
    if not o:
        return err(404, "That order does not exist.")
    if o["status"] != order_status.AWAITING_PAYMENT:
        return err(409, "Only an order that is awaiting payment can be confirmed as paid.")
    b = await body_of(request)
    amount = clean_int(b.get("amount"), 1, MAX_PRICE * 100)
    if amount is None:
        return err(400, "Enter the amount you received, in naira.")
    if amount != o["total"]:
        return err(
            409,
            f"The amount received (₦{amount:,}) does not match the order total (₦{o['total']:,}). "
            "Check the payment before confirming.",
        )
    method = clean_text(b.get("method"), 20).lower()
    if method not in PAY_METHODS:
        return err(400, "Choose how the payment was received.")
    reference = clean_text(b.get("reference"), 80)
    if not reference:
        return err(400, "Enter the bank or transfer reference so the payment can be traced.")
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    record = {
        "paid": True,
        "paidAmount": amount,
        "paidMethod": method,
        "paidReference": reference,
        "paidAt": now,
        "confirmedBy": auth.actor_name(request),
    }
    ok = await db.confirm_payment(
        order_id, order_status.AWAITING_PAYMENT, order_status.PAID, record
    )
    if not ok:
        return err(409, "That order was just changed by someone else. Please refresh.")
    await db.add_audit(
        auth.actor_name(request),
        "payment_confirmed",
        order_id,
        {"amount": amount, "method": method, "reference": reference, "orderTotal": o["total"]},
    )
    return {"order": await db.get_order(order_id)}


@router.get("/audit")
async def audit(subject: str = ""):
    return {"entries": await db.get_audit(subject.strip()[:40] or None, 100)}


@router.get("/customers")
async def customers():
    orders = await db.get_all_orders()
    seen: dict[str, dict] = {}
    for o in orders:
        c = seen.setdefault(
            o["user"], {"email": o["user"], "phone": o["phone"], "orders": 0, "spent": 0}
        )
        c["orders"] += 1
        if o["status"] != order_status.CANCELLED:
            c["spent"] += o["total"]
    out = []
    for email, c in seen.items():
        u = await db.get_user_by_email(email)
        out.append({**c, "name": (u or {}).get("name", "")})
    return {"customers": sorted(out, key=lambda c: -c["spent"])}


@router.post("/images")
async def upload_image(request: Request, file: UploadFile = File(...)):
    """Accept one product photo. Returns the /media/ path to save on the product."""
    raw = await file.read(images.MAX_BYTES + 1)
    try:
        data = await run_in_threadpool(images.process, raw)
    except images.BadImage as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    image_id = images.new_id()
    await db.save_image(image_id, data)
    await db.add_audit(auth.actor_name(request), "image_uploaded", image_id, {"bytes": len(data)})
    return {"url": f"/media/{image_id}", "bytes": len(data)}


@router.get("/discounts")
async def list_discount_codes():
    return {"codes": await db.list_discounts()}


@router.post("/discounts")
async def save_discount_code(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    rule, problem = discounts.validate_definition(body if isinstance(body, dict) else {})
    if problem:
        return JSONResponse({"error": problem}, status_code=400)
    existing = await db.get_discount(rule["code"])
    await db.save_discount(rule)
    await db.add_audit(
        auth.actor_name(request),
        "discount_changed" if existing else "discount_created",
        rule["code"],
        rule,
    )
    return {"code": rule}


@router.get("/notifications")
async def list_notifications(status: str | None = None, limit: int = 100):
    """The notification outbox: what was sent, what is waiting, and what gave up.

    Only fixed labels are returned (http_401, network, not configured); never a provider body,
    a token, or the manager's address. Order ids let staff find the order in the feed.
    """
    if status not in (None, "pending", "processing", "sent", "failed"):
        return err(400, "Unknown notification status.")
    return {
        "jobs": await notifications.jobs(status, limit),
        "setup": await notifications.status(),
    }


@router.post("/notifications/{job_id}/retry")
async def retry_notification(job_id: str):
    """Try a failed notification again. A sent job is refused, so nothing is sent twice."""
    if not await notifications.retry(job_id):
        return err(409, "That notification was already sent or cannot be retried.")
    await notifications.process_due(5)
    return {"ok": True}

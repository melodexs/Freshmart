"""New-order notifications for the shop manager.

One order event, two channels: an email through the existing Resend mailer and a WhatsApp
Business Platform message through Meta's Cloud API. Both are optional and both are honest about
it: when a channel is not configured the dashboard says so and nothing is sent.

Rules this module keeps:

* Nothing is sent until the order has been committed; the caller runs this after `db.add_order`.
* A notification can never fail an order. Every call is wrapped, and the caller runs it as a
  background task so the customer's response is never delayed by a slow provider.
* One order event notifies once. The claim is written on the order itself before anything is
  sent, so a retried call, a duplicate task or a status change cannot send a second message.
* Everything shown in a message comes from the stored order, never from the request body.

The email needs RESEND_API_KEY, EMAIL_FROM and PUBLIC_URL (already used by password resets) plus
MANAGER_EMAIL for the recipient. WhatsApp needs WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID and
WHATSAPP_MANAGER_NUMBER, and because business-initiated messages must use an approved template,
WHATSAPP_TEMPLATE_NAME as well. See docs/notifications.md.
"""

from __future__ import annotations

from datetime import UTC, datetime

from . import catalogue, db, mailer, order_status, whatsapp


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def pay_label(order: dict, bank_name: str) -> str:
    """What the customer actually chose, in words the manager recognises."""
    if order.get("payMethod") == "before":
        return f"Bank transfer ({bank_name})" if bank_name else "Bank transfer"
    return "Pay on Delivery"


async def order_context(order: dict) -> dict:
    """The facts for a notification, all read back from the stored order and the store settings."""
    bank = await catalogue.bank_details()
    items = [
        {"name": line.get("name", ""), "qty": line.get("qty", 0), "price": line.get("price", 0)}
        for line in order.get("items") or []
    ]
    return {
        "id": order.get("id", ""),
        "date": order.get("date", ""),
        "customerName": order.get("customerName") or order.get("user", ""),
        "phone": order.get("phone", ""),
        "address": order.get("address", ""),
        "area": order.get("city", ""),
        "items": items,
        "subtotal": order.get("subtotal", 0),
        "deliveryFee": order.get("deliveryFee", 0),
        "total": order.get("total", 0),
        "payMethod": order.get("payMethod", ""),
        "payLabel": pay_label(order, bank.get("bank", "")),
        "status": order.get("status", order_status.AWAITING),
        "adminUrl": mailer.admin_url(),
    }


def _already_notified(order: dict) -> bool:
    detail = order.get("paymentDetail") or {}
    return bool(detail.get("notified"))


async def order_placed(order: dict) -> dict:
    """Notify the manager that an order was placed. Safe to call twice; never raises."""
    try:
        fresh = await db.get_order(order.get("id", "")) or order
        if _already_notified(fresh):
            return {"sent": False, "reason": "already notified"}
        # Claim first: if the process dies mid-send we prefer a missed message to a duplicate one.
        await db.merge_payment_detail(fresh["id"], {"notified": {"claimedAt": now_iso()}})
        ctx = await order_context(fresh)
        email_ok = await mailer.send_new_order(ctx)
        whatsapp_result = await whatsapp.send_new_order(ctx)
        result = {
            "at": now_iso(),
            "email": "sent" if email_ok else ("off" if not mailer.configured() else "failed"),
            "whatsapp": whatsapp_result,
        }
        await db.merge_payment_detail(fresh["id"], {"notified": result})
        return result
    except Exception:  # noqa: BLE001 - a notification must never break an order
        return {"sent": False, "reason": "error"}


def status() -> dict:
    """What is configured right now, for the admin dashboard and the setup docs."""
    return {
        "email": {
            "ready": mailer.configured() and bool(mailer.manager_address()),
            "provider": "Resend",
            "reason": mailer.not_configured_reason(),
        },
        "whatsapp": {
            "ready": whatsapp.configured(),
            "provider": "Meta WhatsApp Cloud API",
            "reason": whatsapp.not_configured_reason(),
        },
    }

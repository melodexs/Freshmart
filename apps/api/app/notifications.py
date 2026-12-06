"""New-order notifications for the shop manager: a durable outbox with retries.

One order event, two channels: email through the existing Resend mailer and WhatsApp through
Meta's Cloud API. Both are optional and both are honest about it.

Why an outbox instead of a marker on the order: a message that was claimed but never delivered
must be retried, not suppressed. Each (order, channel) pair is one job row with a status
(pending, processing, sent, failed), an attempt count, a short last error and a next retry time.
A worker claims a job atomically before calling a provider, so two workers cannot send the same
message, and a worker that dies mid-send leaves a stale claim that is picked up again after the
lease rather than lost forever.

Rules this module keeps:

* Jobs are queued only after the order is committed, and only for channels that are configured.
* A notification can never fail an order: everything is wrapped, and delivery runs in the
  background, so a slow or broken provider never delays the customer.
* Retries stop after MAX_ATTEMPTS and the job becomes failed, visible to the manager, who can
  retry it by hand. A sent job is never re-queued.
* Everything in a message comes from the stored order, never from the request body.
* Provider errors are stored as short fixed labels (http_401, network, ...), never their bodies.

Configuration is in Render environment variables only; see docs/notifications.md.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from . import catalogue, db, mailer, order_status, whatsapp

MAX_ATTEMPTS = 6
LEASE_SECONDS = 300
BACKOFF_SECONDS = (30, 120, 600, 1800, 7200)


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def iso_in(seconds: int) -> str:
    return (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


def backoff_seconds(attempts: int) -> int:
    """How long to wait before the next try, by how many tries have been made."""
    i = max(0, min(int(attempts or 1) - 1, len(BACKOFF_SECONDS) - 1))
    return BACKOFF_SECONDS[i]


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


def email_ready() -> bool:
    return bool(mailer.configured() and mailer.manager_address())


def channel_ready(channel: str) -> bool:
    return email_ready() if channel == "email" else whatsapp.configured()


async def queue_for_order(order: dict) -> list[str]:
    """Create one job per configured channel. Idempotent: a second call creates nothing new."""
    queued = []
    for channel in ("email", "whatsapp"):
        if channel_ready(channel) and await db.ensure_notification_job(order["id"], channel):
            queued.append(channel)
    return queued


async def notify_new_order(order: dict) -> dict:
    """Queue the order's notifications and try them at once. Safe to call twice; never raises."""
    try:
        fresh = await db.get_order(order.get("id", "")) or order
        queued = await queue_for_order(fresh)
        await process_due(5)
        return {"queued": queued}
    except Exception:  # noqa: BLE001 - a notification must never break an order
        return {"queued": []}


async def _deliver(job: dict) -> None:
    """Send one claimed job and record the outcome. Never raises."""
    order = await db.get_order(job.get("orderId", ""))
    if not order:
        await db.finish_notification_job(job["id"], "failed", "order not found")
        return
    ctx = await order_context(order)
    try:
        if job.get("channel") == "email":
            # The job id is the idempotency key: a retry after a crash is not a second email.
            ok, reason = await mailer.send_new_order(ctx, job["id"])
        else:
            ok, reason = await whatsapp.send_new_order(ctx)
    except Exception:  # noqa: BLE001 - a provider must never break the worker
        ok, reason = False, "error"
    if ok:
        await db.finish_notification_job(job["id"], "sent")
        return
    if reason == "not configured":
        # The channel is switched off, not broken: no retry loop, and the reason says so.
        await db.finish_notification_job(job["id"], "failed", "not configured")
        return
    attempts = int(job.get("attempts") or 1)
    if attempts >= MAX_ATTEMPTS:
        await db.finish_notification_job(job["id"], "failed", reason)
        return
    await db.finish_notification_job(
        job["id"], "pending", reason, iso_in(backoff_seconds(attempts))
    )


async def process_due(limit: int = 10) -> int:
    """Deliver whatever is due. Returns how many jobs were handled."""
    handled = 0
    for _ in range(max(1, limit)):
        job = await db.claim_notification_job(LEASE_SECONDS)
        if not job:
            break
        await _deliver(job)
        handled += 1
    return handled


async def worker(stop: asyncio.Event, interval: float = 20.0) -> None:
    """Retry loop for the app's lifetime. Waits one interval before its first pass."""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
            return
        except TimeoutError:
            pass
        try:
            await process_due(20)
        except Exception:  # noqa: BLE001 - the worker must survive a bad pass
            pass


async def retry(job_id: str) -> bool:
    """Put a failed job back in the queue. A sent job is refused."""
    return await db.retry_notification_job(job_id)


async def jobs(status: str | None = None, limit: int = 100) -> list[dict]:
    return await db.list_notification_jobs(status, limit)


async def status() -> dict:
    """What is configured right now, plus the outbox counts, for the dashboard."""
    counts = await db.notification_counts()
    return {
        "email": {
            "ready": email_ready(),
            "provider": "Resend",
            "reason": mailer.not_configured_reason(),
        },
        "whatsapp": {
            "ready": whatsapp.configured(),
            "provider": "Meta WhatsApp Cloud API",
            "reason": whatsapp.not_configured_reason(),
        },
        "queue": counts,
    }

"""Outgoing email. Not connected yet, and honest about it.

No email provider has been given to the store, so `configured()` is False and nothing is ever sent or
reported as sent. To switch it on, set RESEND_API_KEY, EMAIL_FROM (a sender on a domain verified with
the provider) and PUBLIC_URL (the shop's own address, for example https://freshmart-melodexs.onrender.com).

PUBLIC_URL is used for every link in an email. It is never taken from the request, because a forged
Host header could otherwise point a reset link at an attacker's website.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from fastapi.concurrency import run_in_threadpool


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def public_url() -> str:
    u = _env("PUBLIC_URL").rstrip("/")
    return u if u.startswith("https://") else ""


def configured() -> bool:
    return bool(_env("RESEND_API_KEY") and _env("EMAIL_FROM") and public_url())


def manager_address() -> str:
    """Where new-order email goes. A separate MANAGER_EMAIL, so resets and alerts can differ."""
    return _env("MANAGER_EMAIL")


def admin_url() -> str:
    """The dashboard link, built from PUBLIC_URL only, never from the request."""
    base = public_url()
    return f"{base}/admin" if base else ""


def not_configured_reason() -> str:
    """A short, honest reason for the dashboard. Never contains a key."""
    if not _env("RESEND_API_KEY"):
        return "No Resend API key is set."
    if not _env("EMAIL_FROM"):
        return "No sender address is set."
    if not public_url():
        return "No PUBLIC_URL is set, so email links cannot be built safely."
    if not manager_address():
        return "No MANAGER_EMAIL is set, so there is nobody to notify."
    return ""


def _naira(amount) -> str:
    try:
        return f"NGN {int(amount or 0):,}"
    except (TypeError, ValueError):
        return "NGN 0"


def _post(payload: dict, idempotency_key: str = "") -> tuple[bool, str]:
    """(accepted, short_reason). The reason is a fixed label, never the provider's body.

    Resend honours Idempotency-Key for 24 hours: a retry that carries the same key is not sent
    twice, which closes the window where we crash after the provider accepted the message but
    before we marked the job sent.
    """
    headers = {
        "Authorization": f"Bearer {_env('RESEND_API_KEY')}",
        "Content-Type": "application/json",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key[:256]
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode(),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 - fixed https URL
            return (200 <= r.status < 300, "" if r.status < 300 else f"http_{r.status}")
    except urllib.error.HTTPError as e:
        # The body can echo the recipient; the status code is enough to act on.
        return False, f"http_{e.code}"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False, "network"


async def send_reset(email: str, token: str) -> bool:
    """Send the reset link. True only if the provider accepted the message."""
    if not configured():
        return False
    link = f"{public_url()}/reset-password?token={token}"
    ok, _ = await run_in_threadpool(
        _post,
        {
            "from": _env("EMAIL_FROM"),
            "to": [email],
            "subject": "Reset your OGS password",
            "text": f"Use this link within 30 minutes to choose a new password:\n\n{link}\n\nIf you did not ask for this, ignore this email and your password stays the same.",
        },
    )
    return ok


async def send_new_order(ctx: dict, idempotency_key: str = "") -> tuple[bool, str]:
    """Email the manager about a new order. (accepted, short_reason), never raises."""
    to = manager_address()
    if not configured() or not to:
        return False, "not configured"
    lines = [
        f"New order {ctx['id']}",
        "",
        f"Placed: {ctx['date']}",
        f"Customer: {ctx['customerName']}",
        f"Phone: {ctx['phone']}",
        f"Deliver to: {ctx['address']}",
        f"Area: {ctx['area']}",
        "",
        "Items:",
    ]
    for item in ctx["items"]:
        lines.append(f"  {item['qty']} x {item['name']} at {_naira(item['price'])}")
    lines += [
        "",
        f"Goods subtotal: {_naira(ctx['subtotal'])}",
        f"Delivery fee: {_naira(ctx['deliveryFee'])}",
        f"Total: {_naira(ctx['total'])}",
        f"Payment: {ctx['payLabel']}",
        f"Status: {ctx['status']}",
    ]
    if ctx["adminUrl"]:
        lines += ["", f"Open the orders dashboard: {ctx['adminUrl']}"]
    return await run_in_threadpool(
        _post,
        {
            "from": _env("EMAIL_FROM"),
            "to": [to],
            "subject": f"New order {ctx['id']} - {_naira(ctx['total'])}",
            "text": "\n".join(lines),
        },
        idempotency_key,
    )

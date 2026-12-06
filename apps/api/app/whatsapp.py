"""WhatsApp Business Platform messages to the shop manager, through Meta's Cloud API.

This is the official Meta WhatsApp Business Platform (graph.facebook.com). No WhatsApp Web
automation, no browser scraping, no personal-account tricks: those break the platform rules and
get numbers banned.

Business-initiated messages (which this is: the shop messaging the manager without the manager
having written first) must use an approved template. So a template name is part of the
configuration, not an optional extra. The template body is expected to take these parameters, in
this order:

    1. order reference
    2. customer name and phone
    3. order total
    4. payment method
    5. delivery area
    6. order status
    7. admin dashboard link

Example body to submit for approval:

    New order {{1}} from {{2}} for {{3}}. Payment: {{4}}. Area: {{5}}. Status: {{6}}. Dashboard: {{7}}

Configuration (Render environment variables, never in the repo):

    WHATSAPP_TOKEN             permanent System User token with whatsapp_business_messaging
    WHATSAPP_PHONE_NUMBER_ID   the sender's phone number ID (not the phone number itself)
    WHATSAPP_MANAGER_NUMBER    the manager's number in international form, digits only (234...)
    WHATSAPP_TEMPLATE_NAME     the approved template name
    WHATSAPP_TEMPLATE_LANG     optional, defaults to en_US
    WHATSAPP_GRAPH_VERSION     optional, defaults to v21.0
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from fastapi.concurrency import run_in_threadpool


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def manager_number() -> str:
    """Digits only, as the Cloud API wants it. Empty when unset or obviously wrong."""
    raw = re.sub(r"\D", "", _env("WHATSAPP_MANAGER_NUMBER"))
    # International form only: a local Nigerian number (0803...) must be sent as 234803...
    if raw.startswith("0") or not 10 <= len(raw) <= 15:
        return ""
    return raw


def configured() -> bool:
    return bool(
        _env("WHATSAPP_TOKEN")
        and _env("WHATSAPP_PHONE_NUMBER_ID")
        and manager_number()
        and _env("WHATSAPP_TEMPLATE_NAME")
    )


def not_configured_reason() -> str:
    """A short, honest reason for the dashboard. Never contains a token or a number."""
    if configured():
        return ""
    if not _env("WHATSAPP_TOKEN"):
        return "No WhatsApp access token is set."
    if not _env("WHATSAPP_PHONE_NUMBER_ID"):
        return "No WhatsApp phone number ID is set."
    if not manager_number():
        return "No valid manager WhatsApp number is set (international digits, for example 2348030000000)."
    if not _env("WHATSAPP_TEMPLATE_NAME"):
        return "No approved message template is set; business-initiated messages need one."
    return "WhatsApp is not configured."


def template_parameters(ctx: dict) -> list[str]:
    """The seven body parameters, in the order the template expects. Built from stored data only."""
    who = ctx.get("customerName") or "Customer"
    if ctx.get("phone"):
        who = f"{who} ({ctx['phone']})"
    return [
        str(ctx.get("id", "")),
        who,
        f"NGN {int(ctx.get('total') or 0):,}",
        str(ctx.get("payLabel", "")),
        str(ctx.get("area", "")),
        str(ctx.get("status", "")),
        str(ctx.get("adminUrl", "")),
    ]


def _post(payload: dict) -> tuple[bool, str]:
    """(accepted, short_reason). Never the provider body: it can echo the number."""
    phone_id = _env("WHATSAPP_PHONE_NUMBER_ID")
    version = _env("WHATSAPP_GRAPH_VERSION") or "v21.0"
    req = urllib.request.Request(
        f"https://graph.facebook.com/{version}/{phone_id}/messages",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {_env('WHATSAPP_TOKEN')}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 - fixed https URL
            return (200 <= r.status < 300, "" if r.status < 300 else f"http_{r.status}")
    except urllib.error.HTTPError as e:
        return False, f"http_{e.code}"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        # Deliberately quiet: the error body can echo the number and the token header must never
        # be logged. The caller records the short label only.
        return False, "network"


async def send_new_order(ctx: dict) -> tuple[bool, str]:
    """(accepted, short_reason). Never raises, never blocks the order."""
    if not configured():
        return False, "not configured"
    payload = {
        "messaging_product": "whatsapp",
        "to": manager_number(),
        "type": "template",
        "template": {
            "name": _env("WHATSAPP_TEMPLATE_NAME"),
            "language": {"code": _env("WHATSAPP_TEMPLATE_LANG") or "en_US"},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": value} for value in template_parameters(ctx)
                    ],
                }
            ],
        },
    }
    try:
        return await run_in_threadpool(_post, payload)
    except Exception:  # noqa: BLE001 - a notification must never break an order
        return False, "error"

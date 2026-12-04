"""Monnify client for the pay-before-delivery bank transfer flow.

Only this module talks to Monnify. Routes and the payments service call in here, so:

* credentials stay in backend environment variables and never reach a browser, a response
  body, a log line or a commit;
* the access token is cached in memory and refreshed shortly before it expires;
* every failure is turned into a ``MonnifyError`` whose message is safe to show a human.

The flow (verified against the sandbox before writing this):

1. ``POST /api/v1/auth/login`` with HTTP Basic ``apiKey:secretKey`` -> ``accessToken``.
2. ``POST /api/v1/merchant/transactions/init-transaction`` -> ``transactionReference``.
3. ``POST /api/v1/merchant/bank-transfer/init-payment`` -> a one-time account number.
4. ``GET  /api/v2/merchant/transactions/query`` -> the authoritative payment status.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import weakref

from fastapi.concurrency import run_in_threadpool

from . import config, db

TIMEOUT_SECONDS = 30
# Monnify's sandbox sits behind Cloudflare, which rejects requests that identify themselves as
# Python's default client ("Python-urllib/3.x") with HTTP 403 "error code: 1010". Every call must
# therefore carry a truthful application identity of our own.
USER_AGENT = "Freshmart-OGS/1.0 (+https://freshmart-melodexs.onrender.com)"

# Refresh this many seconds before the token Monnify gave us actually expires.
TOKEN_REFRESH_MARGIN = 60

_TOKEN: dict[str, object] = {"value": "", "expires_at": 0.0}
# One lock per event loop. A lock bound to a dead loop (tests, restarts) must never be reused.
_TOKEN_LOCKS: weakref.WeakKeyDictionary[object, asyncio.Lock] = weakref.WeakKeyDictionary()


def _token_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _TOKEN_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _TOKEN_LOCKS[loop] = lock
    return lock


class MonnifyError(Exception):
    """A Monnify call failed. The message is safe to show a human, and holds no secrets.

    ``transient`` separates "try again in a moment" (network trouble, a 5xx, a timeout) from
    "this request will never work" (bad contract, rejected payload). The order lifecycle treats
    the two very differently: a temporary outage must not cancel a customer's order.
    """

    def __init__(
        self,
        message: str,
        *,
        transient: bool = False,
        status: int | None = None,
        response_code: str = "",
        stage: str = "",
        upstream_message: str = "",
    ) -> None:
        # The message itself is sanitised too: an upstream body that echoes a credential must
        # not survive in str(exc), a traceback or a log line, not just in the stored fields.
        safe_message = safe_text(message)
        super().__init__(safe_message)
        self.transient = transient
        # Diagnostics for the admin payment view. Sanitised, never a header, key or token.
        self.status = status
        self.response_code = response_code
        self.stage = stage
        self.upstream_message = safe_text(upstream_message or safe_message)


def is_ready() -> bool:
    """True when payments can be taken. False when Monnify is off, with the reason in config."""
    return bool(config.MONNIFY_READY)


async def offered() -> bool:
    """True when a new pay-before order may be given a Monnify account.

    The owner can switch this off from the admin settings. The gateway itself stays configured,
    so a webhook or a verification for an order that already has an account keeps working; only
    the customer-facing offer stops.
    """
    if not is_ready():
        return False
    return (await db.get_setting("monnify_offered", True)) is not False


def disabled_reason() -> str:
    return config.MONNIFY_DISABLED_REASON


# ---------- transport ----------


def _request_sync(method: str, url: str, payload: dict | None, headers: dict) -> tuple[int, dict]:
    """One HTTP call, done in a worker thread so the event loop stays free.

    Returns (status, parsed body). HTTP errors are returned, not raised, because Monnify puts a
    useful message in the body of a 4xx.
    """
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    for key, value in headers.items():
        req.add_header(key, value)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:  # noqa: S310
            body = resp.read().decode(errors="replace")
            return resp.status, _parse(body)
    except urllib.error.HTTPError as exc:
        return exc.code, _parse(exc.read().decode(errors="replace"))
    except urllib.error.URLError as exc:
        raise MonnifyError("Could not reach Monnify. Please try again.", transient=True) from exc
    except TimeoutError as exc:
        raise MonnifyError(
            "Monnify did not answer in time. Please try again.", transient=True
        ) from exc


def _parse(body: str) -> dict:
    """Monnify's own replies are JSON. Anything else came from an intermediary, not the API."""
    text = (body or "").strip()
    if not text:
        return {"_edge": True, "responseMessage": ""}
    try:
        parsed = json.loads(text)
    except ValueError:
        return {"_edge": True, "responseMessage": text[:200]}
    if not isinstance(parsed, dict):
        return {"_edge": True, "responseBody": parsed}
    return parsed


_AUTH_VALUE = re.compile(
    r"(?i)\bauthorization\b\s*[:=]\s*(?:(?:bearer|basic)\s+)?"
    r"(?:\"[^\"]*\"|'[^']*'|[^\s,;\"']+)"
)
_KEY_PATTERNS = re.compile(
    r"(Bearer\s+[^\s,;]+|Basic\s+[^\s,;]+|MK_[A-Za-z0-9_]+|SK_[A-Za-z0-9_]+|eyJ[A-Za-z0-9._-]{10,})"
)
# A configured secret is only worth matching literally when it is long enough not to be a
# substring of ordinary words.
_MIN_SECRET_LENGTH = 8


def _configured_secrets() -> list[str]:
    """Our own credentials, read from the environment at call time, never logged themselves."""
    return [
        value
        for value in (config.MONNIFY_SECRET_KEY, config.MONNIFY_API_KEY)
        if value and len(value) >= _MIN_SECRET_LENGTH
    ]


def safe_text(value: str) -> str:
    """Upstream text that is safe to persist and show staff: no keys, tokens or headers.

    Three passes, most specific first: whole ``Authorization`` header values (with or without a
    scheme), the credential shapes we know (Bearer/Basic, Monnify keys, JWTs), then our own
    configured credentials in case one arrives with no recognisable shape at all. Ordinary words
    survive: only a real value after ``authorization:``/``authorization=`` is removed, so a
    sentence like "check the authorization settings" is left alone.
    """
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    text = _AUTH_VALUE.sub("Authorization: [redacted]", text)
    text = _KEY_PATTERNS.sub("[redacted]", text)
    for secret in _configured_secrets():
        text = text.replace(secret, "[redacted]")
    return text[:200]


def _code(body: dict) -> str:
    return safe_text(str(body.get("responseCode") or ""))[:32]


def _is_transient(status: int, body: dict) -> bool:
    """True when the call deserves another try rather than a cancelled order.

    A JSON error from Monnify is its own verdict. A non-JSON or empty reply came from the edge
    (Cloudflare, a proxy, a gateway) and says nothing about this order, so it is treated as a
    temporary infrastructure problem.
    """
    if body.get("_edge"):
        return True
    return status >= 500 or status == 429


def _basic_auth_header() -> dict:
    raw = f"{config.MONNIFY_API_KEY}:{config.MONNIFY_SECRET_KEY}".encode()
    return {"Authorization": "Basic " + base64.b64encode(raw).decode()}


def _url(path: str, params: dict | None = None) -> str:
    url = f"{config.MONNIFY_BASE_URL}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    return url


async def _send(
    method: str,
    path: str,
    payload: dict | None = None,
    params: dict | None = None,
    *,
    force_auth: bool = False,
):
    return await run_in_threadpool(
        _request_sync, method, _url(path, params), payload, await _auth_header(force_auth)
    )


# ---------- authentication ----------


async def _auth_header(force: bool = False) -> dict:
    return {"Authorization": f"Bearer {await access_token(force)}"}


async def access_token(force: bool = False) -> str:
    """A cached access token, refreshed before it expires (Monnify gives 3599 seconds)."""
    now = time.monotonic()
    if not force and _TOKEN["value"] and float(_TOKEN["expires_at"]) - TOKEN_REFRESH_MARGIN > now:
        return str(_TOKEN["value"])
    async with _token_lock():
        now = time.monotonic()
        if (
            not force
            and _TOKEN["value"]
            and float(_TOKEN["expires_at"]) - TOKEN_REFRESH_MARGIN > now
        ):
            return str(_TOKEN["value"])
        status, body = await run_in_threadpool(
            _request_sync,
            "POST",
            _url("/api/v1/auth/login"),
            {},
            _basic_auth_header(),
        )
        if status != 200 or not body.get("requestSuccessful"):
            raise _error(body, status, "Monnify sign-in failed.", stage="authenticate")
        data = body.get("responseBody") or {}
        token = str(data.get("accessToken") or "")
        if not token:
            raise MonnifyError("Monnify sign-in returned no access token.")
        try:
            ttl = int(data.get("expiresIn") or 3599)
        except (TypeError, ValueError):
            ttl = 3599
        _TOKEN["value"] = token
        _TOKEN["expires_at"] = now + max(ttl - TOKEN_REFRESH_MARGIN, 30)
        return token


def reset_token_cache() -> None:
    """Forget the cached token (tests and staff-triggered retries)."""
    _TOKEN["value"] = ""
    _TOKEN["expires_at"] = 0.0


# ---------- the four calls we actually use ----------


async def init_transaction(
    *, order_id: str, payment_reference: str, amount: int, customer_name: str, customer_email: str
) -> dict:
    """Create the Monnify side of a payment. Returns its ``responseBody``."""
    payload = {
        "amount": float(amount),
        "customerName": customer_name or "OGS customer",
        "customerEmail": customer_email,
        "paymentReference": payment_reference,
        "paymentDescription": f"OGS order {order_id}",
        "contractCode": config.MONNIFY_CONTRACT_CODE,
        "currencyCode": "NGN",
        "paymentMethods": ["ACCOUNT_TRANSFER"],
        "metaData": {"orderId": order_id},
    }
    body = await _checked(
        "POST", "/api/v1/merchant/transactions/init-transaction", payload, "start the payment"
    )
    data = body.get("responseBody") or {}
    if not data.get("transactionReference"):
        raise MonnifyError("Monnify did not return a transaction reference.")
    return data


async def init_payment(transaction_reference: str) -> dict:
    """Ask for the one-time account number that belongs to this transaction."""
    body = await _checked(
        "POST",
        "/api/v1/merchant/bank-transfer/init-payment",
        {"transactionReference": transaction_reference},
        "create the transfer account",
    )
    data = body.get("responseBody") or {}
    if not data.get("accountNumber"):
        raise MonnifyError("Monnify did not return an account number for this payment.")
    return data


async def query_transaction(payment_reference: str) -> dict:
    """The authoritative record of a payment. Used for polling and before trusting a webhook."""
    body = await _checked(
        "GET",
        "/api/v2/merchant/transactions/query",
        None,
        "check the payment",
        params={"paymentReference": payment_reference},
    )
    return body.get("responseBody") or {}


async def _checked(
    method: str, path: str, payload: dict | None, what: str, params: dict | None = None
) -> dict:
    status, body = await _send(method, path, payload, params)
    if status == 401:
        # A stale or revoked token: throw the cached one away, sign in again, retry exactly once.
        reset_token_cache()
        status, body = await _send(method, path, payload, params, force_auth=True)
    if status != 200 or not body.get("requestSuccessful"):
        raise _error(body, status, f"Monnify could not {what}.", stage=what)
    return body


def _error(body: dict, status: int, fallback: str, *, stage: str) -> MonnifyError:
    """One place that turns a failed reply into a diagnostic error, with safe fields only."""
    detail = _message(body, fallback)
    message = "Monnify's gateway refused the request." if body.get("_edge") else detail
    return MonnifyError(
        message,
        transient=_is_transient(status, body),
        status=status,
        response_code=_code(body),
        stage=stage,
        upstream_message=detail,
    )


def _message(body: dict, fallback: str) -> str:
    text = str(body.get("responseMessage") or "").strip()
    if not text:
        return fallback
    return text[:200]


# ---------- webhook signature ----------


def verify_signature(raw_body: bytes, signature: str | None) -> bool:
    """Monnify signs the raw request body with HMAC-SHA512, keyed by the secret key.

    Compared in constant time. An unsigned request is never valid here: the caller decides what
    to do about sandbox deliveries that arrive without the header.
    """
    if not signature:
        return False
    expected = hmac.new(
        config.MONNIFY_SECRET_KEY.encode(), raw_body or b"", hashlib.sha512
    ).hexdigest()
    return hmac.compare_digest(expected, signature.strip())

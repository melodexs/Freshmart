"""JWT cookie helpers and auth dependencies."""

from __future__ import annotations

import hmac
import time

import jwt
from fastapi import HTTPException, Request, Response

from . import config


def sign_token(user: dict) -> str:
    now = int(time.time())
    payload = {
        "email": user["email"],
        "name": user["name"],
        "iat": now,
        "exp": now + config.TOKEN_TTL_SECONDS,
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm="HS256")


def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        config.COOKIE_NAME,
        token,
        max_age=config.TOKEN_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=config.COOKIE_SECURE,
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(config.COOKIE_NAME, path="/")


# Sessions issued before a user's last password reset are dead. Only users who have reset appear here,
# so the check on each request is a single dictionary lookup, with no database call.
_revoked_before: dict[str, int] = {}
# Shared-key staff sessions issued before this moment are dead. Kept apart from the per-admin
# cutoffs above: rotating the shared key must not sign a named admin out, and a named admin's
# password change must not sign the whole shared-key team out.
_staff_cutoff: int = 0


def revoke_sessions_before(email: str, when: int) -> None:
    """Called after a password change: any session issued before `when` stops working.

    `when` is in milliseconds. Seconds are accepted and scaled, so a value written by an older
    version of the app still revokes the right sessions after a restart.
    """
    _revoked_before[email] = int(when) * 1000 if int(when) < 10**11 else int(when)


def revoke_staff_sessions_before(when: int) -> None:
    """End every session that signed in with the shared staff key before `when`.

    `when` is in milliseconds. Seconds are accepted and scaled, so a cutoff written by an older
    version of the app still revokes the right sessions.
    """
    global _staff_cutoff
    _staff_cutoff = int(when) * 1000 if int(when) < 10**11 else int(when)


def staff_cutoff() -> int:
    """The current shared-key cutoff in milliseconds, 0 when no rotation has been recorded."""
    return _staff_cutoff


def _issued_ms(claims: dict) -> int:
    if claims.get("iat_ms"):
        return int(claims["iat_ms"])
    return int(claims.get("iat", 0)) * 1000


def current_user(request: Request) -> dict | None:
    """Return the session payload, or None. Never raises."""
    token = request.cookies.get(config.COOKIE_NAME)
    if not token:
        return None
    try:
        payload = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    cutoff = _revoked_before.get(payload.get("email", ""))
    if cutoff and _issued_ms(payload) < cutoff:
        return None
    return payload


def require_auth(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in to continue.")
    return user


STAFF_COOKIE = "fm_staff"
STAFF_TTL_SECONDS = 12 * 60 * 60


def staff_enabled() -> bool:
    """Staff access is on when a key is set, or in local dev (open)."""
    return bool(config.STORE_STAFF_KEY) or not config.IS_PRODUCTION


def check_staff_key(supplied: str) -> bool:
    key = config.STORE_STAFF_KEY
    if not key:
        return not config.IS_PRODUCTION
    return hmac.compare_digest(supplied.encode(), key.encode())


def sign_staff_token(admin: dict | None = None, issued_at_ms: int | None = None) -> str:
    """A staff session. With no admin it is the shared-key session (level 'staff', no name).

    `issued_at_ms` exists for one case: right after a password change, the replacement cookie is
    stamped with the revocation cutoff itself, so it is the only session that survives. The
    standard `iat` stays in the present, so token validation never sees a future timestamp.
    """
    now = int(time.time())
    claims = {
        "role": "staff",
        "iat": now,
        "iat_ms": int(issued_at_ms) if issued_at_ms else int(time.time() * 1000),
        "exp": now + STAFF_TTL_SECONDS,
    }
    if admin:
        claims.update({"level": admin["role"], "email": admin["email"], "name": admin["name"]})
    return jwt.encode(claims, config.JWT_SECRET, algorithm="HS256")


def set_staff_cookie(
    response: Response, admin: dict | None = None, issued_at_ms: int | None = None
) -> None:
    response.set_cookie(
        STAFF_COOKIE,
        sign_staff_token(admin, issued_at_ms),
        max_age=STAFF_TTL_SECONDS,
        httponly=True,
        samesite="strict",
        secure=config.COOKIE_SECURE,
        path="/api/store",
    )


def clear_staff_cookie(response: Response) -> None:
    response.delete_cookie(STAFF_COOKIE, path="/api/store")


def _staff_claims_ok(c: dict) -> bool:
    """A staff token is valid if its role is staff and nothing issued later has killed it.

    A session with no email is the shared-key session: it dies when the key is rotated. A named
    admin's session carries its email and is governed by that admin's own password cutoffs.
    """
    if c.get("role") != "staff":
        return False
    if not c.get("email") and _staff_cutoff and _issued_ms(c) < _staff_cutoff:
        return False
    cutoff = _revoked_before.get(c.get("email", ""))
    return not (cutoff and _issued_ms(c) < cutoff)


def is_staff(request: Request) -> bool:
    if not config.STORE_STAFF_KEY and not config.IS_PRODUCTION:
        return True  # open in local development only
    # Header still works for scripts/curl.
    if check_staff_key(request.headers.get("x-staff-key", "")) and config.STORE_STAFF_KEY:
        return True
    token = request.cookies.get(STAFF_COOKIE)
    if not token:
        return False
    try:
        return _staff_claims_ok(jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"]))
    except jwt.PyJWTError:
        return False


def staff_identity(request: Request) -> dict:
    """Who is acting: {'name', 'email', 'level'}. The shared key has no person behind it."""
    if check_staff_key(request.headers.get("x-staff-key", "")) and config.STORE_STAFF_KEY:
        return {"name": "Shared staff key", "email": "", "level": "staff"}
    token = request.cookies.get(STAFF_COOKIE)
    if token:
        try:
            c = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
        except jwt.PyJWTError:
            c = {}
        if _staff_claims_ok(c):
            return {
                "name": c.get("name") or "Shared staff key",
                "email": c.get("email", ""),
                "level": c.get("level", "staff"),
            }
        # A token that was revoked by a password change must not fall back to a dev identity.
        if c:
            return {"name": "Signed out", "email": "", "level": "staff"}
    if not config.STORE_STAFF_KEY and not config.IS_PRODUCTION:
        return {"name": "Local development", "email": "", "level": "owner"}
    return {"name": "Shared staff key", "email": "", "level": "staff"}


def actor_name(request: Request) -> str:
    """The name to put in the audit log for whoever is acting."""
    return staff_identity(request)["name"]


async def require_owner(request: Request) -> dict:
    """Only a named owner account may pass (never the shared key)."""
    await require_active_staff(request)
    who = staff_identity(request)
    if who["level"] != "owner":
        raise HTTPException(status_code=403, detail="Only the store owner can do that.")
    return who


def require_staff(request: Request) -> None:
    """Protects the store's order feed (customer addresses and phones).

    Accepts a staff session cookie (from POST /api/store/login) or the
    X-Staff-Key header. Disabled in production if STORE_STAFF_KEY is unset.
    """
    if not staff_enabled():
        raise HTTPException(status_code=403, detail="Store feed is disabled.")
    if not is_staff(request):
        raise HTTPException(status_code=401, detail="Staff access required.")


async def require_active_staff(request: Request) -> None:
    """Like require_staff, and for a named admin also checks, on every request, that the account
    is still active and has chosen its own password.

    Until then the session can do nothing except change the password or ask who it is, so the
    first password (which someone else set) cannot be used to run the store.
    """
    require_staff(request)
    who = staff_identity(request)
    if not who["email"]:
        return  # the shared staff key has no account to check
    from . import db

    a = await db.get_admin(who["email"])
    if not a or not a["active"]:
        raise HTTPException(status_code=401, detail="Staff access required.")
    if a["mustChange"]:
        raise HTTPException(status_code=403, detail="Choose your own password first.")


async def staff_allowed(request: Request) -> bool:
    """True when this request may act as staff right now (the yes/no form of require_active_staff)."""
    if not staff_enabled() or not is_staff(request):
        return False
    who = staff_identity(request)
    if not who["email"]:
        return True
    from . import db

    a = await db.get_admin(who["email"])
    return bool(a and a["active"] and not a["mustChange"])

"""Apply a shared-key rotation to staff sessions that are already signed in.

A staff cookie is a signed JWT and holds no copy of the shared key, so replacing
`STORE_STAFF_KEY` only stops the old key working at sign-in: a cookie minted before the change
keeps working until it expires. This module closes that gap. It stores a short fingerprint of the
configured key, and when the fingerprint no longer matches what the store remembers it writes a
cutoff and asks `auth` to reject shared-key sessions issued before it.

The key itself is never stored, logged or returned: only 16 hex characters of its SHA-256.

The cutoff is persisted (`staff_session_cutoff`) so a restart keeps enforcing it, and it is
re-applied both at startup and by a light background check, because `auth` keeps its cutoffs in
memory for a single dictionary lookup per request.
"""

from __future__ import annotations

import asyncio
import hashlib
import time

from . import auth, config, db

# How often the running app re-reads the rotation state. Cheap: one settings read per interval.
CHECK_SECONDS = 60
_ROTATION_KEY = "staff_key_rotation"
_CUTOFF_KEY = "staff_session_cutoff"


def fingerprint(key: str) -> str:
    """A short, non-reversible marker for the configured key. Never the key itself."""
    return hashlib.sha256(key.encode()).hexdigest()[:16]


async def apply(db_module=db) -> bool:
    """Make the running app agree with the configured key. True when a rotation was applied."""
    key = config.STORE_STAFF_KEY
    if not key:
        return False
    now_fp = fingerprint(key)
    stored = await db_module.get_setting(_ROTATION_KEY, {}) or {}
    known = stored.get("fingerprint", "") if isinstance(stored, dict) else ""
    cutoff = await db_module.get_setting(_CUTOFF_KEY, 0) or 0
    if known == now_fp:
        # Same key as last time: honour the cutoff already recorded, so a restart is enough.
        if isinstance(cutoff, int) and cutoff:
            auth.revoke_staff_sessions_before(cutoff)
        return False
    # No fingerprint yet (this code's first run) or a different key: end every shared-key session.
    when = int(time.time() * 1000)
    await db_module.set_setting(_ROTATION_KEY, {"fingerprint": now_fp, "rotatedAt": when})
    await db_module.set_setting(_CUTOFF_KEY, when)
    auth.revoke_staff_sessions_before(when)
    await db_module.add_audit(
        "system",
        "staff_key_rotation",
        "shared staff key",
        {"fingerprint": now_fp, "reason": "key changed" if known else "first run"},
    )
    return True


async def watch(stop: asyncio.Event, seconds: int = CHECK_SECONDS) -> None:
    """Re-check while the app runs, so a rotation does not have to wait for a restart."""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=seconds)
        except TimeoutError:
            pass
        if stop.is_set():
            return
        try:
            await apply()
        except Exception as e:  # a failed read must never take the task, or the app, down
            print(f"staff key check skipped: {type(e).__name__}")

"""Rotating the shared staff key must end the sessions that were signed in with the old one.

A staff cookie is a signed JWT and holds no copy of the key, so before this feature a rotation only
stopped the old key working at sign-in: cookies already issued kept working for up to 12 hours.
These tests prove the cutoff closes that gap without touching named admins or customers.
"""

from __future__ import annotations

import asyncio

import pytest

KEY_ONE = "first-shared-key-1"
KEY_TWO = "second-shared-key-2"
OWNER = {
    "name": "Onwe Christian Okwudiri",
    "email": "onwechristian02@gmail.com",
    "phone": "8130055678",
}
FIRST = "Temp-Start-1"
CHOSEN = "A-Better-Passphrase-9"


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def staff_sign_in(c, key):
    return c.post("/api/store/login", json={"key": key})


def staff_route(c):
    """A route that needs an active staff session."""
    return c.get("/api/store/notifications")


def remember_cookie(c, name="fm_staff"):
    return c.cookies.get(name)


def restore_cookie(c, value, path="/api/store"):
    c.cookies.set("fm_staff", value, path=path)


@pytest.fixture
def shop(client, monkeypatch):
    """A production-shaped shop: a key is configured, and the owner exists."""
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", KEY_ONE)
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    monkeypatch.setattr(config, "FIRST_OWNER_NAME", OWNER["name"])
    monkeypatch.setattr(config, "FIRST_OWNER_EMAIL", OWNER["email"])
    monkeypatch.setattr(config, "FIRST_OWNER_PHONE", OWNER["phone"])
    monkeypatch.setattr(config, "FIRST_OWNER_PASSWORD", FIRST)
    from app.routes import admins

    run(admins.seed_first_owner())
    return client


def apply():
    from app import staff_guard

    return run(staff_guard.apply())


def test_a_rotation_rejects_the_cookie_issued_with_the_old_key(shop, monkeypatch):
    from app import config

    assert apply() is True  # first run records the key in use
    assert staff_sign_in(shop, KEY_ONE).status_code == 200
    old_cookie = remember_cookie(shop)
    assert staff_route(shop).status_code == 200

    monkeypatch.setattr(config, "STORE_STAFF_KEY", KEY_TWO)
    assert apply() is True  # the key changed

    restore_cookie(shop, old_cookie)
    assert staff_route(shop).status_code == 401, "the session minted with the old key must be dead"


def test_the_old_key_string_is_refused_and_the_new_one_works(shop, monkeypatch):
    from app import config

    apply()
    assert staff_sign_in(shop, KEY_ONE).status_code == 200
    monkeypatch.setattr(config, "STORE_STAFF_KEY", KEY_TWO)
    apply()

    assert staff_sign_in(shop, KEY_ONE).status_code == 401
    fresh = staff_sign_in(shop, KEY_TWO)
    assert fresh.status_code == 200
    assert staff_route(shop).status_code == 200, "a session opened with the new key must work"


def test_a_fresh_session_survives_a_later_start_with_the_same_key(shop):
    apply()
    assert staff_sign_in(shop, KEY_ONE).status_code == 200
    cookie = remember_cookie(shop)

    assert apply() is False, "nothing changed, so nothing should be revoked"
    restore_cookie(shop, cookie)
    assert staff_route(shop).status_code == 200


def test_a_customer_session_survives_a_rotation(shop, monkeypatch):
    from app import config

    assert (
        shop.post(
            "/api/auth/signup",
            json={
                "name": "Ada",
                "phone": "08030000000",
                "email": "ada@example.com",
                "password": "secret1",
            },
        ).status_code
        == 200
    )
    customer = remember_cookie(shop, "fm_token")
    assert shop.get("/api/auth/me").status_code == 200

    apply()
    monkeypatch.setattr(config, "STORE_STAFF_KEY", KEY_TWO)
    apply()

    shop.cookies.set("fm_token", customer, path="/")
    assert shop.get("/api/auth/me").status_code == 200, "customers must not be signed out"
    assert shop.get("/api/store/notifications").status_code == 401, "a customer is still not staff"


def test_a_named_admin_session_survives_a_rotation(shop, monkeypatch):
    from app import config

    apply()
    assert (
        shop.post(
            "/api/store/admin-login", json={"email": OWNER["email"], "password": FIRST}
        ).status_code
        == 200
    )
    assert (
        shop.post("/api/store/change-password", json={"current": FIRST, "new": CHOSEN}).status_code
        == 200
    )
    admin_cookie = remember_cookie(shop)
    assert shop.get("/api/store/me").json()["email"] == OWNER["email"]

    monkeypatch.setattr(config, "STORE_STAFF_KEY", KEY_TWO)
    apply()

    restore_cookie(shop, admin_cookie)
    assert shop.get("/api/store/me").json()["email"] == OWNER["email"], (
        "a named admin keeps working"
    )


def test_the_cutoff_and_a_fingerprint_are_stored_but_never_the_key(shop):
    from app import db, staff_guard

    apply()
    cutoff = run(db.get_setting("staff_session_cutoff", 0))
    rotation = run(db.get_setting("staff_key_rotation", {}))
    assert isinstance(cutoff, int) and cutoff > 0
    assert rotation["fingerprint"] == staff_guard.fingerprint(KEY_ONE)
    assert KEY_ONE not in str(rotation) and len(rotation["fingerprint"]) == 16


def test_a_restart_still_enforces_the_stored_cutoff(shop, monkeypatch):
    """The cutoff lives in the store, so a fresh process rejects the old cookie too."""
    from app import auth, config

    apply()
    assert staff_sign_in(shop, KEY_ONE).status_code == 200
    cookie = remember_cookie(shop)
    monkeypatch.setattr(config, "STORE_STAFF_KEY", KEY_TWO)
    apply()

    # A new process starts with an empty in-memory cutoff and has to read it back.
    monkeypatch.setattr(auth, "_staff_cutoff", 0)
    assert apply() is False, "the key has not changed again"
    assert auth.staff_cutoff() > 0, "the recorded cutoff must be re-applied"

    restore_cookie(shop, cookie)
    assert staff_route(shop).status_code == 401


def test_a_rotation_is_written_to_the_audit_log(shop, monkeypatch):
    from app import config, db

    seen = []

    async def spy(actor, action, subject, detail):
        seen.append((actor, action, subject, detail))

    monkeypatch.setattr(db, "add_audit", spy)
    apply()
    monkeypatch.setattr(config, "STORE_STAFF_KEY", KEY_TWO)
    apply()

    assert [s[1] for s in seen] == ["staff_key_rotation", "staff_key_rotation"]
    assert seen[-1][0] == "system" and seen[-1][3]["reason"] == "key changed"
    assert KEY_TWO not in str(seen), "the key itself must never be recorded"


def test_no_key_configured_is_a_no_op(client, monkeypatch):
    from app import config, staff_guard

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "")
    assert run(staff_guard.apply()) is False

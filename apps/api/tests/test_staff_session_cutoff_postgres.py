"""The staff-key rotation against real PostgreSQL.

The JSON store's behaviour is covered in test_staff_session_cutoff.py. This file proves the SQL
side: the fingerprint and the cutoff really land in the `settings` table, so a fresh process (a
restart, or another instance) reads them back and keeps refusing the old sessions.
Skipped when DATABASE_URL is not set.
"""

from __future__ import annotations

import asyncio
import os

import pytest

if not os.environ.get("DATABASE_URL", "").strip():
    pytest.skip(
        "DATABASE_URL is not set: Postgres rotation tests skipped.", allow_module_level=True
    )


@pytest.fixture()
def store(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from app import auth, config, db, staff_guard
    from app import db_postgres as pg

    loop = asyncio.new_event_loop()

    def run(coro):
        return loop.run_until_complete(coro)

    run(db.init())
    run(
        pg._pool.execute(
            "DELETE FROM settings WHERE key IN ('staff_key_rotation','staff_session_cutoff')"
        )
    )
    monkeypatch.setattr(auth, "_staff_cutoff", 0)
    yield db, config, auth, staff_guard, run
    run(pg._pool.close())


def test_the_fingerprint_and_cutoff_are_stored_in_settings(store):
    db, config, auth, staff_guard, run = store
    config.STORE_STAFF_KEY = "postgres-key-one"
    assert run(staff_guard.apply()) is True

    rotation = run(db.get_setting("staff_key_rotation", {}))
    cutoff = run(db.get_setting("staff_session_cutoff", 0))
    assert rotation["fingerprint"] == staff_guard.fingerprint("postgres-key-one")
    assert isinstance(cutoff, int) and cutoff > 0
    assert "postgres-key-one" not in str(rotation)


def test_a_fresh_process_reads_the_cutoff_back_and_refuses_old_sessions(store):
    db, config, auth, staff_guard, run = store
    config.STORE_STAFF_KEY = "postgres-key-one"
    run(staff_guard.apply())  # first run records the key in use

    # A session opened with that key, after the first run.
    from app import auth as auth_module

    old = auth_module.sign_staff_token(None)
    claims = auth_module.jwt.decode(old, config.JWT_SECRET, algorithms=["HS256"])
    assert auth_module._staff_claims_ok(claims) is True

    config.STORE_STAFF_KEY = "postgres-key-two"
    assert run(staff_guard.apply()) is True

    # New process: empty in-memory state, same database.
    auth_module.revoke_staff_sessions_before(0)
    auth_module._staff_cutoff = 0
    assert run(staff_guard.apply()) is False
    assert auth_module.staff_cutoff() > 0
    assert auth_module._staff_claims_ok(claims) is False


def test_the_same_key_does_not_revoke_a_newer_session(store):
    db, config, auth, staff_guard, run = store
    from app import auth as auth_module

    config.STORE_STAFF_KEY = "postgres-key-one"
    run(staff_guard.apply())
    fresh = auth_module.sign_staff_token(None)
    claims = auth_module.jwt.decode(fresh, config.JWT_SECRET, algorithms=["HS256"])

    assert run(staff_guard.apply()) is False
    assert auth_module._staff_claims_ok(claims) is True

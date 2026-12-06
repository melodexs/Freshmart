"""The notification outbox against real PostgreSQL.

The JSON store's outbox is covered in test_notifications.py. This file proves the SQL side: the
unique job per (order, channel), the atomic SKIP LOCKED claim, the stale-lease recovery and the
retry rule. Skipped when DATABASE_URL is not set, so a normal run stays fast.
"""

from __future__ import annotations

import asyncio
import os

import pytest

if not os.environ.get("DATABASE_URL", "").strip():
    pytest.skip("DATABASE_URL is not set: Postgres outbox tests skipped.", allow_module_level=True)


@pytest.fixture()
def store(monkeypatch):
    """A fresh Postgres-backed db module with an empty outbox."""
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from app import db
    from app import db_postgres as pg

    loop = asyncio.new_event_loop()

    def run(coro):
        return loop.run_until_complete(coro)

    run(db.init())
    run(pg._pool.execute("DELETE FROM notification_jobs"))
    yield db, run
    run(pg._pool.close())


def test_a_job_is_created_once_per_order_and_channel(store):
    db, run = store
    assert run(db.ensure_notification_job("FM_PG_1", "email")) is True
    assert run(db.ensure_notification_job("FM_PG_1", "email")) is False
    assert run(db.ensure_notification_job("FM_PG_1", "whatsapp")) is True
    assert len(run(db.list_notification_jobs())) == 2


def test_the_claim_is_exclusive(store):
    db, run = store
    run(db.ensure_notification_job("FM_PG_2", "email"))
    first = run(db.claim_notification_job())
    assert first and first["orderId"] == "FM_PG_2"
    assert first["status"] == "processing" and first["attempts"] == 1
    assert run(db.claim_notification_job()) is None


def test_a_dead_worker_is_recovered_after_the_lease(store):
    db, run = store
    run(db.ensure_notification_job("FM_PG_3", "email"))
    held = run(db.claim_notification_job())
    recovered = run(db.claim_notification_job(lease_seconds=-1))
    assert recovered and recovered["id"] == held["id"] and recovered["attempts"] == 2


def test_finish_and_retry_rules(store):
    db, run = store
    run(db.ensure_notification_job("FM_PG_4", "whatsapp"))
    job = run(db.claim_notification_job())
    run(db.finish_notification_job(job["id"], "pending", "network", "2000-01-01T00:00:00Z"))
    listed = run(db.list_notification_jobs("pending"))
    assert listed[0]["lastError"] == "network" and listed[0]["nextAttemptAt"].startswith("2000")

    run(db.finish_notification_job(job["id"], "sent"))
    assert run(db.retry_notification_job(job["id"])) is False  # a sent job is never re-queued
    assert run(db.notification_counts())["sent"] == 1

    run(db.ensure_notification_job("FM_PG_5", "email"))
    failed = run(db.claim_notification_job())
    run(db.finish_notification_job(failed["id"], "failed", "http_401"))
    assert run(db.retry_notification_job(failed["id"])) is True
    assert run(db.list_notification_jobs("pending"))[0]["orderId"] == "FM_PG_5"

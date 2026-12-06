"""Pre-merge checks for the notification outbox: persistence, worker, retry safety, idempotency."""

from __future__ import annotations

import asyncio
import sys

import pytest

SIGNUP = {
    "name": "Ada",
    "email": "ada@example.com",
    "phone": "08022222222",
    "password": "secret123",
}
ORDER = {
    "items": [{"productId": "p1", "optionIndex": 1, "qty": 2}],
    "address": "12 Market Road",
    "city": "Otukpo",
    "payMethod": "delivery",
    "name": "Ada",
    "phone": "08022222222",
}


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


@pytest.fixture
def env(monkeypatch):
    for key, value in (
        ("RESEND_API_KEY", "test-key"),
        ("EMAIL_FROM", "shop@example.test"),
        ("PUBLIC_URL", "https://example.test"),
        ("MANAGER_EMAIL", "manager@example.test"),
        ("WHATSAPP_TOKEN", "test-token"),
        ("WHATSAPP_PHONE_NUMBER_ID", "123456"),
        ("WHATSAPP_MANAGER_NUMBER", "2348030000000"),
        ("WHATSAPP_TEMPLATE_NAME", "new_order"),
    ):
        monkeypatch.setenv(key, value)


def patch_providers(sent):
    from app import mailer, whatsapp

    def email_post(payload, idempotency_key=""):
        sent.append(("email", idempotency_key))
        return True, ""

    def whatsapp_post(payload):
        sent.append(("whatsapp", ""))
        return True, ""

    mailer._post = email_post
    whatsapp._post = whatsapp_post


def test_the_email_carries_the_job_id_as_its_idempotency_key(client, env):
    from app import mailer, notifications, whatsapp

    sent = []
    patch_providers(sent)
    client.post("/api/auth/signup", json=SIGNUP)
    assert client.post("/api/orders", json=ORDER).status_code == 200
    jobs = run(notifications.jobs())
    email_job = [j for j in jobs if j["channel"] == "email"][0]
    assert ("email", email_job["id"]) in sent
    # The key is the job id, so a retry of the same job reuses it and Resend refuses a duplicate.
    assert mailer.send_new_order is not None and whatsapp.send_new_order is not None


def test_pending_jobs_survive_a_restart_and_are_picked_up(tmp_path, monkeypatch, env):
    """The outbox lives in the store, not in memory: a new process sends what the old one left."""
    monkeypatch.setenv("DATA_FILE", str(tmp_path / "db.json"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("ENV", raising=False)

    def fresh_app():
        for name in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
            del sys.modules[name]
        from fastapi.testclient import TestClient

        from app.main import app

        return TestClient(app)

    # First run: an order is committed and the provider is down, so the job stays pending.
    sent = []
    with fresh_app() as first:
        from app import db, mailer, whatsapp

        def down_email(payload, idempotency_key=""):
            return False, "network"

        mailer._post = down_email
        whatsapp._post = lambda payload: (False, "network")
        first.post("/api/auth/signup", json=SIGNUP)
        assert first.post("/api/orders", json=ORDER).status_code == 200
        jobs = run(db.list_notification_jobs())
        assert {j["status"] for j in jobs} == {"pending"}

    # Second run: a brand new process over the same file, with working providers.
    sent = []
    with fresh_app():
        from app import db, notifications

        patch_providers(sent)
        due = [j for j in run(db.list_notification_jobs()) if j["status"] == "pending"]
        assert len(due) == 2
        # Make them due (their backoff is in the future) exactly as the admin retry would.
        for job in due:
            assert run(db.retry_notification_job(job["id"])) is True
        assert run(notifications.process_due(10)) == 2
        assert {j["status"] for j in run(db.list_notification_jobs())} == {"sent"}
    assert len(sent) == 2


def test_the_worker_loop_sends_due_jobs(client, env):
    from app import db, notifications

    sent = []
    patch_providers(sent)
    run(db.ensure_notification_job("FMWORKER1", "email"))
    run(
        db.add_order(
            {
                "id": "FMWORKER1",
                "date": "2026-12-06T00:00:00Z",
                "items": [],
                "subtotal": 100,
                "deliveryFee": 0,
                "total": 100,
                "address": "a",
                "phone": "p",
                "city": "Otukpo",
                "customerName": "A",
                "payMethod": "delivery",
                "status": "Awaiting delivery",
                "user": "a@b.c",
                "paymentDetail": {},
            }
        )
    )

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(notifications.worker(stop, interval=0.01))
        await asyncio.sleep(0.2)
        stop.set()
        await task

    run(scenario())
    assert run(db.list_notification_jobs("sent"))


def test_retry_needs_staff_and_never_resends_a_sent_job(client, env, monkeypatch):
    from app import config, db, notifications

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    sent = []
    patch_providers(sent)
    client.post("/api/auth/signup", json=SIGNUP)
    assert client.post("/api/orders", json=ORDER).status_code == 200
    email_job = [j for j in run(notifications.jobs()) if j["channel"] == "email"][0]
    assert email_job["status"] == "sent"

    # No staff key: cannot even read the outbox.
    assert client.get("/api/store/admin/notifications").status_code == 401
    assert client.post(f"/api/store/admin/notifications/{email_job['id']}/retry").status_code == 401

    # Staff: a sent job is refused, an unknown job is refused, and nothing is sent again.
    before = len(sent)
    r = client.post(
        f"/api/store/admin/notifications/{email_job['id']}/retry",
        headers={"X-Staff-Key": "staff-key"},
    )
    assert r.status_code == 409
    assert (
        client.post(
            "/api/store/admin/notifications/does-not-exist/retry",
            headers={"X-Staff-Key": "staff-key"},
        ).status_code
        == 409
    )
    assert len(sent) == before
    # A retry never creates a second job for the same order and channel.
    assert len(run(db.list_notification_jobs())) == 2


def test_the_listing_reports_every_state_and_the_setup(client, env, monkeypatch):
    from app import config, db, notifications

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-key")
    hdr = {"X-Staff-Key": "staff-key"}
    patch_providers([])
    client.post("/api/auth/signup", json=SIGNUP)
    assert client.post("/api/orders", json=ORDER).status_code == 200
    jobs = run(notifications.jobs())
    email_job = [j for j in jobs if j["channel"] == "email"][0]
    wa_job = [j for j in jobs if j["channel"] == "whatsapp"][0]

    # One sent, one failed: each state is a legal filter and returns only its own jobs.
    run(db.finish_notification_job(wa_job["id"], "failed", "network"))
    sent = client.get("/api/store/admin/notifications?status=sent", headers=hdr)
    failed = client.get("/api/store/admin/notifications?status=failed", headers=hdr)
    assert sent.status_code == failed.status_code == 200
    assert [j["id"] for j in sent.json()["jobs"]] == [email_job["id"]]
    assert [j["id"] for j in failed.json()["jobs"]] == [wa_job["id"]]
    assert failed.json()["jobs"][0]["lastError"] == "network"
    # The setup block says what is configured, and never carries a token or an address.
    setup = failed.json()["setup"]
    assert setup["email"]["ready"] is True and setup["whatsapp"]["ready"] is True
    assert "test-token" not in failed.text and "manager@example.test" not in failed.text
    assert set(setup["queue"]) == {"pending", "processing", "sent", "failed"}
    assert (
        client.get("/api/store/admin/notifications?status=nonsense", headers=hdr).status_code == 400
    )

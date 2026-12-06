"""The notification outbox: delivery, retries, isolation and the staff view.

Everything here is synthetic: no provider is called, no email is sent and no order is real.
"""

from __future__ import annotations

import asyncio

import pytest

# The client fixture reloads the app modules, so every test imports them from inside: patching a
# module imported at collection time would patch a stale copy and let the real provider be called.

SIGNUP = {
    "name": "Ada Obi",
    "email": "ada@example.com",
    "phone": "08022222222",
    "password": "secret123",
}
ORDER = {
    "items": [{"productId": "p1", "optionIndex": 1, "qty": 2}],
    "address": "12 Market Road",
    "city": "Otukpo",
    "payMethod": "delivery",
    "name": "Ada Obi",
    "phone": "08022222222",
}


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


@pytest.fixture
def channels(client, monkeypatch):
    """Both channels configured, providers captured instead of called."""
    from app import mailer, notifications, whatsapp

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
    sent = {"email": [], "whatsapp": []}
    state = {"email_ok": True, "whatsapp_ok": True}

    def email_post(payload, idempotency_key=""):
        sent["email"].append(payload)
        sent.setdefault("email_keys", []).append(idempotency_key)
        return (state["email_ok"], "" if state["email_ok"] else "http_401")

    def whatsapp_post(payload):
        sent["whatsapp"].append(payload)
        return (state["whatsapp_ok"], "" if state["whatsapp_ok"] else "network")

    monkeypatch.setattr(mailer, "_post", email_post)
    monkeypatch.setattr(whatsapp, "_post", whatsapp_post)
    # A failure must not be retried inside the same pass; a test that wants the retry moves time.
    monkeypatch.setattr(notifications, "backoff_seconds", lambda attempts: 3600)
    return {
        "sent": sent,
        "state": state,
        "mailer": mailer,
        "whatsapp": whatsapp,
        "notifications": notifications,
    }


@pytest.fixture
def shopper(client):
    r = client.post("/api/auth/signup", json=SIGNUP)
    assert r.status_code == 200, r.text
    return client


def place(shopper, **overrides):
    body = {**ORDER, **overrides}
    return shopper.post("/api/orders", json=body)


def jobs(status=None):
    from app import db

    return run(db.list_notification_jobs(status, 100))


def test_a_placed_order_notifies_both_channels(channels, shopper):
    r = place(shopper)
    assert r.status_code == 200, r.text
    order = r.json()["order"]
    assert len(channels["sent"]["email"]) == 1
    assert len(channels["sent"]["whatsapp"]) == 1
    mail = channels["sent"]["email"][0]
    assert mail["to"] == ["manager@example.test"]
    assert order["id"] in mail["subject"]
    body = mail["text"]
    for expected in (
        "Ada Obi",
        "08022222222",
        "12 Market Road",
        "Otukpo",
        "2 x Local Rice (5 cups)",
        "Delivery fee: NGN 0",
        "Total: NGN 3,800",
        "Pay on Delivery",
        "https://example.test/admin",
    ):
        assert expected in body, expected
    wa = channels["sent"]["whatsapp"][0]
    assert wa["to"] == "2348030000000"
    assert wa["template"]["name"] == "new_order"
    assert wa["template"]["components"][0]["parameters"][0]["text"] == order["id"]
    assert {j["channel"]: j["status"] for j in jobs()} == {"email": "sent", "whatsapp": "sent"}


def test_a_provider_failure_is_retried_and_then_succeeds(channels, shopper):
    channels["state"]["email_ok"] = False
    assert place(shopper).status_code == 200
    assert len(channels["sent"]["email"]) == 1
    email_job = [j for j in jobs() if j["channel"] == "email"][0]
    assert email_job["status"] == "pending" and email_job["attempts"] == 1
    assert email_job["lastError"] == "http_401"
    # The working channel was not held back by the broken one.
    assert len(channels["sent"]["whatsapp"]) == 1
    # The backoff is still in the future, so nothing is retried yet.
    assert run(channels["notifications"].process_due(10)) == 0

    channels["state"]["email_ok"] = True
    db = __import__("app").db
    assert run(db.retry_notification_job(email_job["id"])) is True
    assert run(channels["notifications"].process_due(10)) == 1
    assert len(channels["sent"]["email"]) == 2
    assert [j for j in jobs() if j["channel"] == "email"][0]["status"] == "sent"


def test_a_job_that_gives_up_is_failed_and_staff_can_retry_it(channels, shopper, monkeypatch):
    monkeypatch.setattr(channels["notifications"], "MAX_ATTEMPTS", 1)
    channels["state"]["email_ok"] = False
    assert place(shopper).status_code == 200
    failed = jobs("failed")
    assert [j["channel"] for j in failed] == ["email"]
    assert failed[0]["attempts"] == 1 and failed[0]["lastError"] == "http_401"

    listed = shopper.get("/api/store/admin/notifications?status=failed")
    assert listed.status_code == 200
    assert listed.json()["jobs"][0]["id"] == failed[0]["id"]
    assert listed.json()["setup"]["email"]["ready"] is True

    channels["state"]["email_ok"] = True
    retried = shopper.post(f"/api/store/admin/notifications/{failed[0]['id']}/retry")
    assert retried.status_code == 200, retried.text
    assert len(channels["sent"]["email"]) == 2
    assert jobs("sent") and not jobs("failed")

    again = shopper.post(f"/api/store/admin/notifications/{failed[0]['id']}/retry")
    assert again.status_code == 409


def test_one_order_notifies_once_even_if_the_task_runs_twice(channels, shopper):
    r = place(shopper)
    order = r.json()["order"]
    assert run(channels["notifications"].notify_new_order(order))["queued"] == []
    assert run(channels["notifications"].notify_new_order(order))["queued"] == []
    assert len(channels["sent"]["email"]) == 1
    assert len(jobs()) == 2


def test_a_claim_is_exclusive_and_a_dead_worker_is_recovered(channels, shopper):
    assert place(shopper).status_code == 200
    # A fresh order's jobs are already sent; queue a new one by hand to watch the claim.
    run(__import__("app").db.ensure_notification_job("FM_TEST_CLAIM", "email"))
    first = run(__import__("app").db.claim_notification_job())
    assert first and first["orderId"] == "FM_TEST_CLAIM"
    assert first["status"] == "processing" and first["attempts"] == 1
    # A second worker gets nothing: the job is held.
    assert run(__import__("app").db.claim_notification_job()) is None
    # The holder dies without finishing. Once the lease is past, the same job is claimable again.
    recovered = run(__import__("app").db.claim_notification_job(lease_seconds=-1))
    assert recovered and recovered["id"] == first["id"] and recovered["attempts"] == 2


@pytest.mark.parametrize(
    "email_on, whatsapp_on, email_ok, whatsapp_ok, expect_email, expect_whatsapp",
    [
        (True, True, True, True, 1, 1),
        (True, False, True, True, 1, 0),
        (False, True, True, True, 0, 1),
        (False, False, True, True, 0, 0),
        (True, True, False, True, 1, 1),
        (True, True, True, False, 1, 1),
    ],
)
def test_channels_are_independent(
    channels,
    shopper,
    monkeypatch,
    email_on,
    whatsapp_on,
    email_ok,
    whatsapp_ok,
    expect_email,
    expect_whatsapp,
):
    if not email_on:
        monkeypatch.delenv("RESEND_API_KEY", raising=False)
    if not whatsapp_on:
        monkeypatch.delenv("WHATSAPP_TOKEN", raising=False)
    channels["state"]["email_ok"] = email_ok
    channels["state"]["whatsapp_ok"] = whatsapp_ok
    assert place(shopper).status_code == 200
    assert len(channels["sent"]["email"]) == expect_email
    assert len(channels["sent"]["whatsapp"]) == expect_whatsapp


def test_unconfigured_channels_say_so_plainly(client, monkeypatch):
    for key in (
        "RESEND_API_KEY",
        "EMAIL_FROM",
        "PUBLIC_URL",
        "MANAGER_EMAIL",
        "WHATSAPP_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "WHATSAPP_MANAGER_NUMBER",
        "WHATSAPP_TEMPLATE_NAME",
    ):
        monkeypatch.delenv(key, raising=False)
    from app import notifications

    state = run(notifications.status())
    assert state["email"]["ready"] is False and state["email"]["reason"]
    assert state["whatsapp"]["ready"] is False and state["whatsapp"]["reason"]
    assert state["queue"] == {"pending": 0, "processing": 0, "sent": 0, "failed": 0}
    body = client.get("/api/store/admin/alerts").json()
    assert body["channels"]["email"] is False and body["channels"]["whatsapp"] is False
    assert set(body["channelSetup"]) == {"email", "whatsapp", "queue"}


def test_a_broken_provider_never_breaks_the_order(channels, shopper, monkeypatch):
    def boom(payload):
        raise RuntimeError("provider exploded with token test-token")

    monkeypatch.setattr(channels["mailer"], "_post", boom)
    r = place(shopper)
    assert r.status_code == 200
    stored = run(__import__("app").db.get_order(r.json()["order"]["id"]))
    assert stored and stored["total"] == 3800
    email_job = [j for j in jobs() if j["channel"] == "email"][0]
    assert email_job["lastError"] == "error"
    assert "test-token" not in email_job["lastError"]


def test_the_message_uses_stored_values_not_the_browser(channels, shopper):
    r = place(shopper, subtotal=1, total=1, deliveryFee=0, status="Delivered", name="Forged Name")
    assert r.status_code == 200
    body = channels["sent"]["email"][0]["text"]
    # The name is the one the customer typed and the order stored; everything about money and
    # state comes from the stored order, not from the forged fields.
    assert "Customer: Forged Name" in body
    assert "Total: NGN 3,800" in body
    assert "Total: NGN 1" not in body
    assert "Status: Awaiting delivery" in body and "Delivered" not in body


def test_the_staff_endpoints_need_staff(client, monkeypatch):
    from app import config

    # Local dev is deliberately open; production is not. Close it for this test.
    monkeypatch.setattr(config, "STORE_STAFF_KEY", "s3cret")
    assert client.get("/api/store/admin/notifications").status_code == 401
    assert client.post("/api/store/admin/notifications/x/retry").status_code == 401
    ok = client.get("/api/store/admin/notifications", headers={"X-Staff-Key": "s3cret"})
    assert ok.status_code == 200

"""First-owner seeding must say, in the start-up log, exactly why it did or did not create an owner.

Before this, `lifespan` called `seed_first_owner()` and threw the answer away, so "the
FIRST_OWNER_* variables are set but there is still no owner" could not be diagnosed from the
logs at all. These tests pin every outcome, and pin the promise that the log line carries no
secret and no personal detail.
"""

from __future__ import annotations

import asyncio

import pytest

OWNER = {
    "name": "Onwe Christian Okwudiri",
    "email": "onwechristian02@gmail.com",
    "phone": "08130055678",
    "password": "Temp-Start-1",
}


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


@pytest.fixture
def shop(client, monkeypatch):
    """A started app with no owner yet and a clean JSON store."""
    from app import config

    for key, value in (
        ("FIRST_OWNER_NAME", OWNER["name"]),
        ("FIRST_OWNER_EMAIL", OWNER["email"]),
        ("FIRST_OWNER_PHONE", OWNER["phone"]),
        ("FIRST_OWNER_PASSWORD", OWNER["password"]),
    ):
        monkeypatch.setattr(config, key, value)
    return client


def start(capsys):
    """Run the start-up step exactly as lifespan does, and return (result, printed text)."""
    from app.main import seed_first_owner_at_startup

    run(seed_first_owner_at_startup())
    return capsys.readouterr().out


def seed(capsys):
    from app.routes import admins

    result = run(admins.seed_first_owner())
    return result, capsys.readouterr().out


def test_valid_settings_and_no_admin_creates_the_owner_and_says_so(shop, capsys):
    from app import db

    out = start(capsys)
    assert "First-owner setup: first owner created" in out

    admin = run(db.get_admin(OWNER["email"]))
    assert admin["role"] == "owner"
    assert admin["phone"] == "08130055678", "the number is normalised to the 11-digit local form"
    assert admin["mustChange"] is True
    assert admin["passHash"].startswith("$2") and OWNER["password"] not in admin["passHash"]


def test_the_log_names_no_password_phone_email_or_name(shop, capsys):
    out = start(capsys)
    assert out.strip(), "the start-up step must print something"
    for secret in (
        OWNER["password"],
        OWNER["phone"],
        OWNER["phone"][1:],
        OWNER["email"],
        OWNER["email"].split("@")[0],
        OWNER["name"],
        OWNER["name"].split()[0],
        "8130055678",
    ):
        assert secret not in out, f"{secret!r} must not appear in the start-up log"
    assert "$2" not in out, "no hash may be printed"


def test_an_existing_owner_stops_seeding_and_is_reported(shop, capsys):
    from app import db

    start(capsys)
    again, out = seed(capsys)
    assert again.code == "owner-exists"
    assert "an owner already exists" in again.detail
    assert len(run(db.list_admins())) == 1


def test_missing_settings_are_reported_as_not_configured(shop, capsys):
    from app import config

    config.FIRST_OWNER_EMAIL = ""
    config.FIRST_OWNER_PASSWORD = ""
    result, out = seed(capsys)
    assert result.code == "not-configured"
    assert "FIRST_OWNER_EMAIL" in result.detail and "FIRST_OWNER_PASSWORD" in result.detail
    assert out == "", "seeding itself does not print; the start-up step does"


@pytest.mark.parametrize(
    "field, value, expected",
    [
        ("FIRST_OWNER_PHONE", "12345", "FIRST_OWNER_PHONE"),
        ("FIRST_OWNER_EMAIL", "not-an-email", "FIRST_OWNER_EMAIL"),
        ("FIRST_OWNER_NAME", "A", "FIRST_OWNER_NAME"),
        ("FIRST_OWNER_PASSWORD", "short1", "FIRST_OWNER_PASSWORD"),
    ],
)
def test_each_invalid_field_is_named_and_nothing_is_created(shop, capsys, field, value, expected):
    from app import config, db

    monkeypatch_value = value
    setattr(config, field, monkeypatch_value)
    result, _ = seed(capsys)
    assert result.code == "invalid"
    assert expected in result.detail
    for other in (
        "FIRST_OWNER_NAME",
        "FIRST_OWNER_EMAIL",
        "FIRST_OWNER_PHONE",
        "FIRST_OWNER_PASSWORD",
    ):
        if other != expected:
            assert other not in result.detail, "only the field that is wrong may be named"
    assert run(db.list_admins()) == []


def test_an_email_that_is_already_a_staff_admin_is_reported_and_not_promoted(shop, capsys):
    from app import db

    run(
        db.create_admin(
            {
                "email": OWNER["email"],
                "name": "Existing Staff",
                "phone": "08099999999",
                "passHash": "$2b$12$" + "x" * 53,
                "role": "staff",
                "mustChange": False,
                "createdBy": "test",
            }
        )
    )
    result, _ = seed(capsys)
    assert result.code == "email-taken"
    assert "already an admin but not an owner" in result.detail
    kept = run(db.get_admin(OWNER["email"]))
    assert kept["role"] == "staff", "seeding must never raise an existing account to owner"


def test_a_database_failure_is_logged_safely_and_still_stops_startup(shop, capsys, monkeypatch):
    from app import db

    async def boom():
        raise RuntimeError("could not connect to postgresql://user:secret@db.internal/neondb")

    monkeypatch.setattr(db, "list_admins", boom)

    with pytest.raises(RuntimeError):
        start(capsys)
    out = capsys.readouterr().out
    assert "First-owner setup failed: RuntimeError" in out
    assert "secret" not in out and "postgresql://" not in out and "db.internal" not in out

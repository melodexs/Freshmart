"""Admin access: password changes, session revocation, the offline reset tool, staff key rules.

These are the guarantees the store leans on when someone loses an owner password: only a hashed
password is stored, a change signs out older sessions, the shared staff key never becomes an
owner, and no secret comes back in a response or a script's output.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

KEY = {"X-Staff-Key": "staff-secret-key"}
OWNER = {
    "name": "Onwe Christian Okwudiri",
    "email": "onwechristian02@gmail.com",
    "phone": "8130055678",
}
FIRST = "Temp-Start-1"
NEW = "A-Better-Passphrase-9"
ROOT = Path(__file__).resolve().parents[3]


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


@pytest.fixture
def shop(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "STORE_STAFF_KEY", "staff-secret-key")
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    monkeypatch.setattr(config, "FIRST_OWNER_NAME", OWNER["name"])
    monkeypatch.setattr(config, "FIRST_OWNER_EMAIL", OWNER["email"])
    monkeypatch.setattr(config, "FIRST_OWNER_PHONE", OWNER["phone"])
    monkeypatch.setattr(config, "FIRST_OWNER_PASSWORD", FIRST)
    from app.routes import admins

    run(admins.seed_first_owner())
    return client


def sign_in(c, password=FIRST):
    return c.post("/api/store/admin-login", json={"email": OWNER["email"], "password": password})


# ---- sessions end when the password changes ----


def test_a_password_change_signs_out_every_older_session(shop):
    from fastapi.testclient import TestClient

    from app.main import app

    assert sign_in(shop).status_code == 200
    old_cookie = shop.cookies.get("fm_staff")
    assert old_cookie

    # A second device signs in with the same password, then the first one changes it.
    with TestClient(app) as other:
        other.cookies.set("fm_staff", old_cookie)
        assert other.get("/api/store/me").status_code == 200

        r = shop.post("/api/store/change-password", json={"current": FIRST, "new": NEW})
        assert r.status_code == 200, r.text

        # The device that did not change the password is signed out...
        assert other.get("/api/store/me").status_code == 401
        # ...while the one that changed it keeps working on its fresh cookie.
        assert shop.get("/api/store/me").status_code == 200
        assert shop.get("/api/store/me").json()["mustChange"] is False


def test_the_cutoff_survives_a_restart(shop):
    from app import db

    assert sign_in(shop).status_code == 200
    assert (
        shop.post("/api/store/change-password", json={"current": FIRST, "new": NEW}).status_code
        == 200
    )
    stored = run(db.get_setting("session_cutoffs", {}))
    assert isinstance(stored.get(OWNER["email"]), int)


def test_old_password_no_longer_signs_in_and_hash_is_bcrypt(shop):
    from app import db

    assert sign_in(shop).status_code == 200
    assert (
        shop.post("/api/store/change-password", json={"current": FIRST, "new": NEW}).status_code
        == 200
    )
    a = run(db.get_admin(OWNER["email"]))
    assert a["passHash"].startswith("$2") and NEW not in a["passHash"]
    assert sign_in(shop, FIRST).status_code == 401
    assert sign_in(shop, NEW).status_code == 200


# ---- the offline reset tool ----


def _seed_for_script(dbfile: str) -> None:
    env = {**os.environ, "DATA_FILE": dbfile, "JWT_SECRET": "test-secret"}
    env.pop("DATABASE_URL", None)
    seed = (
        "import asyncio\n"
        "from app import db\n"
        "from app.routes.admins import _hash\n"
        "async def main():\n"
        "    await db.init()\n"
        "    await db.create_admin({'email': 'owner@shop.test', 'name': 'Owner',\n"
        "        'phone': '08011111111', 'passHash': _hash('OldPassw0rd!'), 'role': 'owner',\n"
        "        'mustChange': False, 'createdBy': 'test'})\n"
        "asyncio.run(main())\n"
    )
    subprocess.run(
        [sys.executable, "-c", seed], env=env, check=True, cwd=str(ROOT / "apps" / "api")
    )


def _script(dbfile: str, *args: str, stdin: str | None = None):
    env = {**os.environ, "DATA_FILE": dbfile, "JWT_SECRET": "test-secret"}
    env.pop("DATABASE_URL", None)
    return subprocess.run(
        [sys.executable, "scripts/admin_password.py", *args],
        env=env,
        input=stdin,
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )


def test_the_offline_tool_sets_a_hashed_password_and_prints_no_secret(tmp_path):
    dbfile = str(tmp_path / "db.json")
    _seed_for_script(dbfile)

    listed = _script(dbfile, "--list")
    assert listed.returncode == 0 and "owner@shop.test" in listed.stdout
    assert "OldPassw0rd!" not in listed.stdout and "$2b$" not in listed.stdout

    changed = _script(
        dbfile, "--email", "owner@shop.test", "--password-stdin", stdin="NewSecret123!\n"
    )
    assert changed.returncode == 0, changed.stdout + changed.stderr
    assert "NewSecret123!" not in (changed.stdout + changed.stderr)

    data = json.loads(Path(dbfile).read_text())
    admin = data["admins"]["owner@shop.test"]
    assert admin["passHash"].startswith("$2") and "NewSecret123!" not in admin["passHash"]
    assert data["settings"]["session_cutoffs"]["owner@shop.test"] > 0
    assert any(a["action"] == "admin_password_reset" for a in data["audit"])


def test_the_offline_tool_refuses_weak_unknown_and_unchanged_passwords(tmp_path):
    dbfile = str(tmp_path / "db.json")
    _seed_for_script(dbfile)
    assert (
        "at least 8"
        in _script(dbfile, "--email", "owner@shop.test", "--password-stdin", stdin="short\n").stdout
    )
    assert (
        "No admin account"
        in _script(
            dbfile, "--email", "nobody@shop.test", "--password-stdin", stdin="NewSecret123!\n"
        ).stdout
    )
    assert (
        "current password"
        in _script(
            dbfile, "--email", "owner@shop.test", "--password-stdin", stdin="OldPassw0rd!\n"
        ).stdout
    )
    assert json.loads(Path(dbfile).read_text())["admins"]["owner@shop.test"]["passHash"].startswith(
        "$2"
    )


def test_the_offline_tool_can_force_a_change_at_next_sign_in(tmp_path):
    dbfile = str(tmp_path / "db.json")
    _seed_for_script(dbfile)
    r = _script(
        dbfile,
        "--email",
        "owner@shop.test",
        "--password-stdin",
        "--force-change",
        stdin="NewSecret123!\n",
    )
    assert r.returncode == 0
    assert json.loads(Path(dbfile).read_text())["admins"]["owner@shop.test"]["mustChange"] is True


# ---- the shared staff key ----


def test_the_shared_key_is_accepted_and_never_appears_in_a_response(shop):
    r = shop.get("/api/store/me", headers=KEY)
    assert r.status_code == 200
    assert "staff-secret-key" not in r.text
    assert "passHash" not in r.text and "password" not in r.text.lower()
    assert shop.get("/api/store/me", headers={"X-Staff-Key": "wrong"}).status_code == 401
    assert shop.get("/api/store/me").status_code == 401


def test_the_shared_key_cannot_change_an_admin_password_or_act_as_an_owner(shop):
    r = shop.post("/api/store/change-password", headers=KEY, json={"current": FIRST, "new": NEW})
    assert r.status_code == 400
    assert "shared staff key" in r.text
    # Owner-only account management stays out of reach.
    assert shop.get("/api/store/admin/admins", headers=KEY).status_code == 403
    assert (
        shop.post(
            "/api/store/admin/admins",
            headers=KEY,
            json={
                "name": "Sneaky",
                "email": "s@x.com",
                "phone": "08033333333",
                "password": "LongEnough1",
            },
        ).status_code
        == 403
    )


def test_a_password_change_does_not_leak_the_password(shop):
    assert sign_in(shop).status_code == 200
    r = shop.post("/api/store/change-password", json={"current": FIRST, "new": NEW})
    assert r.status_code == 200
    assert NEW not in r.text and FIRST not in r.text
    assert r.json() == {"ok": True}

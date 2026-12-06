#!/usr/bin/env python3
"""Set or list admin passwords from a machine that can reach the store's database.

This is a maintenance tool, not part of the web app. It exists because there is no
admin reset-link flow on purpose: a link needs an email provider, and a link that
changes an owner's password is a bigger risk than an operator with database access.

What it does:

* `--list` prints the admin accounts (email, name, role, active, must change) and
  never prints a hash or a password.
* `--email you@example.com` asks for the new password twice, checks it against the
  same rules the sign-in page uses, stores only a bcrypt hash, and revokes every
  session opened with the old password.

Run it where DATABASE_URL (production) or DATA_FILE (a local copy) points at the
store you mean to change:

    DATABASE_URL="postgres://..." python scripts/admin_password.py --list
    DATABASE_URL="postgres://..." python scripts/admin_password.py --email owner@shop.example

The password is read from the terminal, never from an argument, so it stays out of
shell history and process lists. `--password-stdin` reads one line for scripted use
and is meant for tests and controlled automation only.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

import bcrypt  # noqa: E402

from app import auth, db  # noqa: E402
from app.routes.admins import password_problem  # noqa: E402

MIN_PASSWORD = 8


def hash_password(password: str) -> str:
    """The same bcrypt cost the app uses, so the account behaves identically."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(10)).decode()


def read_password(from_stdin: bool) -> str:
    if from_stdin:
        line = sys.stdin.readline()
        return line.rstrip("\n")
    first = getpass.getpass("New password: ")
    second = getpass.getpass("Repeat it: ")
    if first != second:
        raise SystemExit("The two passwords did not match. Nothing was changed.")
    return first


async def list_admins() -> int:
    admins = await db.list_admins()
    if not admins:
        print("No admin accounts exist yet.")
        return 0
    print(f"{'email':40} {'role':6} {'active':6} {'must change'}")
    for a in sorted(admins, key=lambda x: x["email"]):
        print(f"{a['email']:40} {a['role']:6} {str(bool(a['active'])):6} {bool(a['mustChange'])}")
    return 0


async def set_password(email: str, password: str, force_change: bool) -> int:
    a = await db.get_admin(email)
    if not a:
        print(f"No admin account with the email {email}. Nothing was changed.")
        return 2
    problem = password_problem(password, a)
    if problem:
        print(f"That password is not allowed: {problem} Nothing was changed.")
        return 2
    if bcrypt.checkpw(password.encode(), a["passHash"].encode()):
        print("That is the current password. Nothing was changed.")
        return 2
    await db.update_admin(
        a["email"], passHash=hash_password(password), mustChange=bool(force_change)
    )
    # End every session opened with the old password, on every device, and remember it.
    # Millisecond precision: a session minted in this same second is still older than the cutoff.
    cutoff = int(time.time() * 1000)
    auth.revoke_sessions_before(a["email"], cutoff)
    cutoffs = await db.get_setting("session_cutoffs", {}) or {}
    cutoffs[a["email"]] = cutoff
    await db.set_setting("session_cutoffs", cutoffs)
    await db.add_audit("maintenance tool", "admin_password_reset", a["email"], {"mustChange": bool(force_change)})
    print(f"Password updated for {a['email']} ({a['role']}). Old sessions are signed out.")
    if force_change:
        print("They will be asked to choose their own password at next sign-in.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="List admins or set one admin password.")
    parser.add_argument("--list", action="store_true", help="show admin accounts, no secrets")
    parser.add_argument("--email", help="the admin account to change")
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="read the new password from one line of stdin (tests and controlled automation)",
    )
    parser.add_argument(
        "--force-change",
        action="store_true",
        help="require the owner to choose another password at next sign-in",
    )
    args = parser.parse_args()

    async def run() -> int:
        await db.init()
        try:
            if args.list:
                return await list_admins()
            if not args.email:
                print("Give --email, or --list to see the accounts.")
                return 2
            password = read_password(args.password_stdin)
            if len(password) < MIN_PASSWORD:
                print(f"Use at least {MIN_PASSWORD} characters. Nothing was changed.")
                return 2
            return await set_password(args.email.strip().lower(), password, args.force_change)
        finally:
            close = getattr(db, "close", None)
            if close:
                await close()

    return asyncio.run(run())


if __name__ == "__main__":
    raise SystemExit(main())

# Admin access: passwords and the shared staff key

Two ways in, with different powers.

| | Named admin (email + password) | Shared staff key |
|---|---|---|
| Who | An account in `admins`, role `owner` or `staff` | Whoever holds `STORE_STAFF_KEY` |
| Sign in | `/admin`, email and password | `/admin`, the key box |
| Can change settings, prices, bank details | Yes | Yes |
| Can manage admin accounts (owner only) | Owner: yes | Never |
| Can change an admin password | Own password only | No, the key has no account |
| Session | 12 hours, httpOnly cookie | 12 hours, httpOnly cookie |

The shared key is meant for a small trusted team and for scripts. It is not a substitute for a
named account: it cannot be audited to a person, and anyone holding it has the store's settings.

## How passwords are stored and checked

* Only a bcrypt hash is stored (`passHash`); the plain password never touches the database.
* Wrong passwords lock that one account for 15 minutes, then 1 hour, then 24 hours. An unknown
  email answers exactly like a wrong password, so a lock never confirms an account exists.
* A password set by someone else is marked `mustChange`, and the account can do nothing except
  choose its own password until it does.
* Changing a password ends every session opened with the old one, on every device, and the cutoff
  is stored in the database so a restart cannot revive an old cookie.

## Changing your own password (signed in)

`/admin` → the account menu → Change password. The current password is required, the new one is
checked against the same rules as sign-in, and you are signed in again with a fresh session.

## Resetting a password when nobody can sign in

There is no reset-email link for admins, on purpose: a link needs an email provider and a link that
changes an owner password is a bigger risk than an operator with database access. Use the
maintenance tool instead. It is not part of the web app and is never deployed as an endpoint.

1. In the Render dashboard, open the `freshmart-melodexs` service → Environment → copy the
   `DATABASE_URL` value. Treat it as a secret; do not paste it into chat, an issue or a PR.
2. On a machine with the repository, run:

   ```bash
   DATABASE_URL="postgres://…" python scripts/admin_password.py --list
   DATABASE_URL="postgres://…" python scripts/admin_password.py --email owner@example.com
   ```

   The tool asks for the new password twice (never as an argument, so it stays out of shell
   history), checks it against the sign-in rules, stores only the hash, revokes every old session,
   and writes an audit entry. It prints the email and the outcome, never the password.
3. Optional: `--force-change` marks the account so the owner is asked to choose another password at
   next sign-in. Useful when an operator sets a temporary password.
4. Sign in at `/admin` with the new password.

If the password is lost again, repeat. There is nothing to expire and no link to leak.

## Rotating the shared staff key

The key lives only in the Render environment variable `STORE_STAFF_KEY`. It is compared in constant
time and is never written to the repository, the HTML, an API response or a log.

To rotate it:

1. Generate a new value: `./scripts/new-secret.sh` (64 hex characters). Do not commit it.
2. Render dashboard → `freshmart-melodexs` → Environment → edit `STORE_STAFF_KEY` → paste → Save.
3. Render restarts the service and redeploys the same commit; expect about a minute of downtime.
4. Check: the old key is refused at sign-in, a session opened with the new key works, and a staff
   cookie taken before the change is refused by any staff route.

Impact: every browser signed in with the shared key is signed out and must enter the new key.
Named admin accounts are unaffected because they use their own password. No data, order or payment
setting changes.

### How an old staff session is made to stop working

A staff cookie is a signed JWT and contains no copy of the key, so replacing the key alone would
only stop it working at *sign-in*: a cookie already issued would keep working until it expired
(12 hours). `app/staff_guard.py` closes that gap.

* The app stores a 16-character SHA-256 **fingerprint** of the configured key in the settings table
  (`staff_key_rotation`), never the key. Its first run after this feature ships records the current
  key, which signs out the shared-key sessions that existed at that moment.
* When the fingerprint no longer matches the configured key, the app writes `staff_session_cutoff`
  (milliseconds) and refuses shared-key sessions issued before it. The rotation is written to the
  audit log as `staff_key_rotation`, with the fingerprint and the reason.
* The cutoff is read back at startup and re-checked about once a minute while the app runs, so a
  rotation applies even without a restart, and a restart never revives an old cookie.
* The cutoff only governs sessions with no email, which are the shared-key ones. Named admins and
  customers are governed by their own password cutoffs, so neither is signed out by a rotation.
* `scripts/new-secret.sh` and Render remain the only places the key exists. Nothing reads the key
  back out of the app.

Handover: put the key in the team's password manager, or send it through a channel that is not the
repository, a PR, a CI log or a screenshot. Prefer giving each person a named admin account and
keeping the shared key for scripts only.

## What must not be done

* Do not put the key or a password in Git, a PR description, an issue, a screenshot or CI output.
* Do not add a reset endpoint that accepts the shared key: that would turn the key into a way to
  take over any account.
* Do not edit an admin row by hand in SQL; the hash must be bcrypt and the session cutoff must be
  bumped, which is what the tool does.

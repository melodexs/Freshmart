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

Impact: every browser signed in with the shared key is signed out and must enter the new key.
Named admin accounts are unaffected because they use their own password. No data, order or payment
setting changes.

Handover: put the key in the team's password manager, or send it through a channel that is not the
repository, a PR, a CI log or a screenshot. Prefer giving each person a named admin account and
keeping the shared key for scripts only.

## What must not be done

* Do not put the key or a password in Git, a PR description, an issue, a screenshot or CI output.
* Do not add a reset endpoint that accepts the shared key: that would turn the key into a way to
  take over any account.
* Do not edit an admin row by hand in SQL; the hash must be bcrypt and the session cutoff must be
  bumped, which is what the tool does.

## "The FIRST_OWNER_* variables are set but there is still no owner"

Start-up now prints one line for this, so the question is answered from the log instead of guessed:

```
First-owner setup: <outcome>
```

Seeding runs on every start, once the tables exist. It never overwrites or re-creates anyone, so a
line that says nothing was created is usually correct behaviour, not a fault. Read it like this:

| Log line | What it means | What to do |
| --- | --- | --- |
| `no first owner configured (FIRST_OWNER_EMAIL and FIRST_OWNER_PASSWORD are both required)` | One or both variables are empty or missing for the running service. | Set both in Render → Environment and save; the service restarts. |
| `an owner already exists, so nothing was created or changed` | The admins table already has a row with role `owner` (a restored backup, or an earlier start). | Sign in with that owner, or reset its password with `scripts/admin_password.py --list`. Do not add a second owner to force it. |
| `first owner settings are incomplete or invalid: <fields>` | The named fields fail validation: name under 2 characters, an address that is not an email, a number that is not a Nigerian mobile, or a password under 8 characters. | Correct those fields. The line names the fields, never their values. |
| `that email is already an admin but not an owner, so no owner was created; sign in with it, or set FIRST_OWNER_EMAIL to an address that is not an admin yet` | The address exists as `staff`, so seeding refuses to promote it. | Sign in with that account and have an owner raise its role, or use a different `FIRST_OWNER_EMAIL`. |
| `first owner created; the password must be changed at first sign-in` | It worked. | Sign in at `/admin` with `FIRST_OWNER_EMAIL` and `FIRST_OWNER_PASSWORD`; a password change is required. |
| `First-owner setup failed: <ExceptionType>` | The database refused or the connection failed. The service stops, as it did before. | Check `DATABASE_URL` and that the database is reachable. The exception's message is deliberately not printed, because it can carry a connection string. |

The line never contains a password, a hash, a phone number, an email address, a name, an
environment-variable value or a connection string, so it is safe to paste into a support thread.

A 401 at `/admin` after `first owner created` is not a seeding problem: check the exact address in
`FIRST_OWNER_EMAIL`, and note that repeated wrong passwords lock that one account for 15 minutes,
then 1 hour, then 24 hours, with the same "Email or password is incorrect." reply.

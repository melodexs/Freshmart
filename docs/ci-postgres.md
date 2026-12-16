# Why `api-postgres` could not pull PostgreSQL, and the fix

The `api-postgres` job started PostgreSQL 16 as a GitHub Actions **service container**. Those
containers are created and their images pulled *before* the job's steps run, so no step can
authenticate that first pull. Docker Hub answers anonymous pulls from shared runner addresses
with `HTTP 429 Too Many Requests`, and the job died there:

```
/usr/bin/docker pull postgres:16
Error response from daemon: error from registry: failed to resolve reference
"docker.io/library/postgres:16": failed to authorize: failed to fetch oauth token:
unexpected status from POST request to https://auth.docker.io/token: 429 Too Many Requests
##[error]Docker pull failed with exit code 1
```

No test ever ran, so the failure said nothing about the code.

## The change

The database is now started by a step instead of by `services:`. A step runs after checkout, so
authentication (or a different registry) can happen *before* the pull:

1. If `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` are configured, log in to Docker Hub and pull
   `postgres:16` with the token, which lifts the anonymous limit.
2. Otherwise pull the same image from Google's Docker Hub mirror,
   `mirror.gcr.io/library/postgres:16`.
3. Pull up to three times, start the container with the same credentials and port, wait for
   `pg_isready` for up to 60 seconds, then run the same two test files with the same command.

Nothing about the tests changed: same image tag, same `POSTGRES_PASSWORD=postgres`, same
`POSTGRES_DB=ogs_test`, same port 5432, same `DATABASE_URL`, same `PGSSLMODE=disable`, same
`pytest -q tests/test_monnify_postgres.py tests/test_notifications_postgres.py`. The job is not
optional, not skipped and not softened. If the database never becomes ready the job fails and
prints the container log; if the tests fail the container log is printed too.

## The mirror is the same image, verified

`mirror.gcr.io` is Google's Docker Hub mirror; it serves the Docker Official Image rather than a
rebuilt copy. Checked on 16 December 2026:

| Registry | linux/amd64 digest for `postgres:16` |
|---|---|
| `docker.io/library/postgres:16` | `sha256:93ae0bbaa24901043cb60b584589bc6b899e162bce714b9a78b2d4db5bbce11a` |
| `mirror.gcr.io/library/postgres:16` | `sha256:93ae0bbaa24901043cb60b584589bc6b899e162bce714b9a78b2d4db5bbce11a` |

Same digest, so the runner tests against exactly the bytes it tested against before. The tag is
still `16`, so the major version is unchanged.

## Optional: lift the limit with an access token

Not required, because the mirror path works without it, but if the shop would rather pull from
Docker Hub directly:

1. Create a free Docker Hub account, then **Account settings → Personal access tokens → New
   access token** with read-only scope. Copy the token; it is shown once.
2. In GitHub, open the repository → **Settings → Secrets and variables → Actions → New
   repository secret**, and add:
   - `DOCKERHUB_USERNAME` — the Docker Hub username.
   - `DOCKERHUB_TOKEN` — the access token from step 1.
3. Nothing else changes. The next run logs in before pulling and uses Docker Hub.

Never put the token in a file in the repository, and never paste it into chat.

## What was verified here, and what only CI can verify

Verified locally: the workflow is valid YAML, the job has no `services:` block, the start step's
control flow was exercised with a stub `docker` for the four cases that matter (no secrets, token
present, pull failing twice then succeeding, pull always failing, database never ready), and the
two test files still receive the same command and environment.

Only GitHub can verify the pull itself and the tests against a live PostgreSQL 16; that is what
the next run of the branch reports.

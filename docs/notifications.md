# New-order notifications

When a customer places an order the shop can tell the manager two ways: by email and by WhatsApp.
Both are optional, both are off until configured, and neither can ever fail an order.

The code is `apps/api/app/notifications.py` (orchestration), `mailer.py` (email, the same Resend
account used for password resets) and `whatsapp.py` (Meta WhatsApp Cloud API). The admin dashboard
reports whether each channel is live and, when it is not, why.

## What gets sent

One message per order, sent after the order has been saved, containing:

- order reference, date and time
- customer name and phone
- delivery address and area
- items and quantities
- goods subtotal, delivery fee and total
- payment method (bank transfer, naming the configured bank, or Pay on Delivery)
- current order status
- a link to the admin dashboard (`PUBLIC_URL/admin`)

Every figure comes from the stored order, never from the request body.

## Email

Reuses the existing Resend integration, so the account, domain and key already needed for password
resets are the same ones.

| Variable | What it is |
| --- | --- |
| `RESEND_API_KEY` | Resend API key |
| `EMAIL_FROM` | Sender on a domain verified with Resend |
| `PUBLIC_URL` | `https://freshmart-melodexs.onrender.com` (links are built from this, never from the request) |
| `MANAGER_EMAIL` | Where new-order email goes (can be a different address from the sender) |

Resend has a free tier; check its current limits and pricing before relying on volume. Sending from
your own domain requires verifying it with Resend (DNS records). Until `MANAGER_EMAIL` is set the
dashboard reports "No MANAGER_EMAIL is set, so there is nobody to notify."

## WhatsApp

Implemented against Meta's official WhatsApp Business Platform (Cloud API). No WhatsApp Web
automation, no personal-account tricks: those break Meta's rules and get numbers banned.

Business-initiated messages must use an approved template, so a template is part of the setup, not
an optional extra. Nothing is sent without one.

| Variable | What it is |
| --- | --- |
| `WHATSAPP_TOKEN` | Permanent System User token with `whatsapp_business_messaging` |
| `WHATSAPP_PHONE_NUMBER_ID` | The sender's phone number **ID** (not the number itself) |
| `WHATSAPP_MANAGER_NUMBER` | The manager's number in international digits, for example `2348030000000` (a local `0803...` number is rejected, not guessed) |
| `WHATSAPP_TEMPLATE_NAME` | Name of the approved template |
| `WHATSAPP_TEMPLATE_LANG` | Optional, defaults to `en_US` |
| `WHATSAPP_GRAPH_VERSION` | Optional, defaults to `v21.0` |

### What must be in place before it works

1. A Meta Business account and a WhatsApp Business Account (WABA).
2. A phone number registered to that WABA. It cannot be a number currently used on the WhatsApp app;
   it is registered fresh for the business.
3. The phone number **ID** from the WhatsApp Manager (not the phone number).
4. A permanent System User access token with the messaging permission (temporary 24-hour tokens are
   not suitable for production).
5. An approved **Utility** template with seven body parameters, in this order:
   order reference, customer name and phone, total, payment method, area, status, dashboard link.
   Suggested body for approval:

   ```
   New order {{1}} from {{2}} for {{3}}. Payment: {{4}}. Area: {{5}}. Status: {{6}}. Dashboard: {{7}}
   ```

6. The manager's number added as a recipient. The manager must be reachable on WhatsApp; the first
   message may require them to accept or start the conversation depending on Meta's current policy.

Meta charges for template messages (per-message conversation pricing varies by country and
category). Check Meta's current WhatsApp Business pricing before enabling it. There is no charge
from this application itself, and nothing is charged until the credentials are set and an order is
placed.

Until all four required variables are set, `whatsapp.configured()` is false, the dashboard shows the
specific missing item, and no request is made to Meta.

## The outbox, and what happens when a provider fails

Each (order, channel) pair is one row in `notification_jobs` with a status
(`pending`, `processing`, `sent`, `failed`), an attempt count, a short last error and a next retry
time. That replaced an earlier marker on the order that could suppress a message forever after a
single failure.

- Jobs are queued only after the order is committed, and only for channels that are configured.
- A worker claims a job **atomically** before calling a provider: one statement with
  `FOR UPDATE SKIP LOCKED` on Postgres, one lock-and-mark on the JSON store. Two workers can never
  send the same message.
- A worker that dies mid-send leaves a `processing` row. After a 5 minute lease it is claimed again
  and retried, so a crash cannot lose the notification.
- A failed attempt goes back to `pending` with a backoff (30s, 2m, 10m, 30m, 2h). After six
  attempts the job becomes `failed` and stops retrying.
- Retries are idempotent per job: a job that reached `sent` is never re-queued, so a retry cannot
  produce a second successful message.
- The two channels are separate jobs. One failing never blocks or retries the other.
- A channel that is switched off produces no job at all; if it is switched off between queueing and
  sending, the job ends `failed` with the reason `not configured` rather than looping.
- Notifications run as a background task after the response, so a slow provider never delays the
  customer, and nothing is ever queued for orders that already exist.

Accepted limitation: if the process dies after a provider accepted a message but before the row was
marked `sent`, the retry sends it again. The window is one provider call, and the alternative
(losing the notification) was judged worse.

## Staff view and manual retry

- `GET /api/store/admin/notifications?status=failed` (staff auth) lists jobs with the order id,
  channel, status, attempts, last error and timestamps. Only fixed labels such as `http_401`,
  `network`, `not configured` or `error` are stored, never a provider body, a token or the manager's
  address.
- `POST /api/store/admin/notifications/{job_id}/retry` re-queues a `failed` job and tries it at
  once. A `sent` job is refused with 409, so nothing is sent twice.
- The admin Overview shows a Notifications panel with the failed jobs and a Retry button, and the
  alert banner states plainly whether email and WhatsApp are on or off, with the reason.
- `GET /api/store/admin/alerts` also carries `channels` and `channelSetup` (per-channel ready flag,
  provider and reason) plus `queue` counts.

## Duplicate delivery: what the providers actually guarantee

Neither provider offers exactly-once delivery, so the store does not claim it.

- **Email (Resend).** Every request carries `Idempotency-Key: <job id>`. Resend deduplicates on
  that key for 24 hours, so a retry after a crash between "provider accepted" and "we marked the
  job sent" does not produce a second email. Outside that 24 hour window the key expires.
- **WhatsApp (Meta Cloud API).** The Messages API has no idempotency key. A crash in the same
  window can therefore send the same template twice. The window is one HTTP call wide (a 10 second
  timeout), the lease makes a retry likely rather than certain, and the duplicate is a notification
  to the manager, not a customer-facing or financial action. This is the one remaining duplicate
  risk, and it is accepted deliberately: losing the order alert was judged worse.
- Provider-side at-least-once behaviour (a provider delivering a message twice on its own) cannot
  be controlled from here.

## How jobs are processed

- `notifications.worker()` is started in the FastAPI lifespan (`app/main.py`) and runs in the same
  process as the web server. It waits 20 seconds, then processes up to 20 due jobs, and repeats.
- Placing an order also enqueues and immediately processes that order's jobs, so the normal path
  does not wait for the poll.
- Jobs live in the store (`notification_jobs` table on Postgres, `notificationJobs` in the JSON
  file), so a restart resumes them: the new process starts the worker, which claims anything
  pending, and anything left in `processing` by a dead process is reclaimed after the five minute
  lease.
- The deploy command is `uvicorn app.main:app` with no `--workers`, so one process runs the worker.
  If the service is scaled to several instances, the atomic claim still gives each job to exactly
  one of them.
- On a plan that spins down when idle, retries pause until the next request wakes the service.

## The JSON store and locking

The JSON file store is for local development only; production sets `DATABASE_URL` and uses
Postgres. Its writes take a process-wide `threading.Lock` and are written to a temporary file and
renamed, which is safe for threads inside one process. It does **not** protect two separate
processes writing the same file: two workers would race and could lose an update. Do not run the
JSON store with multiple processes.

## Manual retry

`POST /api/store/admin/notifications/{id}/retry` needs staff auth. It moves a `pending` or `failed`
job back to `pending` with the next attempt due now, and keeps its attempt count. A `sent` job is
refused with 409, an unknown id is refused, and a retry never creates a second job for the same
order and channel. The Overview panel lists failed jobs with the order id, channel, tries and the
short error label, plus counts of sent, waiting, processing and failed.


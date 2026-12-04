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

## Failure behaviour

- Notifications run as a background task after the response, so a slow provider never delays the
  customer.
- Every provider call is wrapped: a failure is recorded as `failed` on the order's
  `paymentDetail.notified` and the order is untouched.
- One order notifies once. The claim is written on the order before sending, so a retried call, a
  duplicate task or a status change cannot send a second message.
- Status changes never notify: only order creation does.
- Provider error bodies are never logged, because they can echo the recipient number; the token is
  never logged at all.

## Checking the configuration

`GET /api/store/admin/alerts` (staff key) returns `channels` (dashboard, email, whatsapp, sms) and
`channelSetup`, which carries a plain-language reason per channel. No token or number is ever
returned.

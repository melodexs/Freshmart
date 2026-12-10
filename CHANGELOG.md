# Changelog

## 2026-12-10 — The 3D hero costs the shop nothing until it is wanted

- The scene is no longer requested when the page is still loading: it waits for the `load` event
  plus a short idle window, then checks the hero is on screen. On a 390 px phone the request now
  starts about 0.4 s after `load`, so the product grid, the photos and the first tap never queue
  behind 573 KB of WebGL.
- The injected scene script is fetched at low priority, so the browser can schedule it around
  product images.
- Devices with 2 GB or less of memory now get the photo hero, like save-data and no-WebGL
  devices. Those three cases fetch no scene at all (verified: `data-hero3d-state="off"`, zero
  requests for `hero3d.js`).
- Cheaper rendering with the same look: sphere/lathe detail 40 → 32 segments (20 → 18 on the low
  tier), the shadow ring 96 → 64 segments, and the drawing buffer capped at 1.6× (1.15× on the low
  tier) instead of 1.75×.
- Motion is now time based rather than frame based, so the produce turns at the same speed at any
  frame rate, and the loop keeps a frame budget (60 fps high, 40 fps low) instead of redrawing on
  every vsync.
- Parallax is attached only on devices with a fine pointer, so a touch drag over the hero cannot
  move the scene.
- One `teardown()` now serves both `dispose()` and a lost context: it stops the loop, disconnects
  the observers, removes the listeners, frees every geometry, material and the environment
  texture, and drops the GL context. A second `start()` on the same container is refused.
- Tests: `tests/hero-loader.test.mjs` grows from 7 to 11 cases (low-memory device, load-event
  gating, low fetch priority). Browser checks: desktop 1440x1000 and mobile 390x844 both animate,
  keep the badge inside the hero, show no horizontal overflow, and keep browsing, search,
  filtering, the cart and the checkout modal working.

## 2026-12-10 — A 3D produce hero and a sharper storefront

- The homepage hero now stages the produce in 3D: seven glossy items (apple, orange, lemon, tomato,
  pear, grapes, carrot) built procedurally with Three.js, lit like a counter, with soft contact
  shadows, a gold halo and a gentle float. It is a separate bundle loaded only on the homepage,
  only after the browser is idle, and only when WebGL is available and save-data is off.
- Nothing about the shop changed. The cart, checkout, orders, staff area, pricing, stock and
  delivery rules are the same code; the scene reads no business data and makes no requests.
- Fallbacks: no WebGL or save-data keeps the previous photo hero untouched; `prefers-reduced-motion`
  renders one still frame and turns off the card animations; if the scene bundle fails to load the
  photos stay. The scene pauses when the hero scrolls away or the tab is hidden.
- Product cards gain a staggered entrance, a depth-on-hover lift, larger serif names and prices,
  pill buttons, and an instant acknowledgement when something goes in the basket (card flash plus
  a popping cart count). Category cards get per-category artwork glows and a visible focus ring.
  All of it is CSS transforms and transitions scoped to the catalogue, so the product page is
  untouched.
- Built with the existing pipeline: `esbuild src/hero3d.ts` into `static/js/hero3d.js`, bundled
  locally with no CDN, and the Content Security Policy is unchanged.
- Tests: `apps/web/tests/hero-loader.test.mjs` pins the loader decision (no WebGL, save-data,
  reduced motion, no hero, one request only). Verified in a real browser through the DevTools
  protocol: catalogue loads, category filter, search, add to cart, quantity change, checkout modal
  for a signed-in customer, reduced-motion still frame, and the photo fallback.

## 2026-12-06 — Customers confirm a cancellation in a Freshmart dialog

- The customer's Cancel order button no longer uses HTMX's `hx-confirm`, which called the
  browser's own `confirm()`. It now opens the same kind of styled dialog as the rest of the
  store, showing the order reference and total, explaining that the items go back on the shelf
  and cannot be undone, and adding a refund line when the order was paid ahead.
- Keep order, the ✕ and a backdrop click close it without sending anything; Escape closes only
  the dialog, not the order list behind it. The request goes to the same
  `POST /ui/orders/{id}/cancel`, only after Confirm cancellation, and the buttons disable and
  show `Cancelling…` so a double press cannot send two requests. A failure restores the buttons
  and explains itself in place; the server-rendered success notice is unchanged.
- A second cancellation attempt now says "Order FM… is already cancelled." instead of the untrue
  "can no longer be cancelled because it is already on its way". Eligibility, ownership checks,
  stock restoration and refund handling are unchanged.
- Tests: `apps/web/tests/cancel-dialog.test.mjs` (10, fake DOM) covers opening, Keep order,
  Escape, backdrop, one request on a double press, failure recovery and retry; `tests/
  test_order_ui.py` asserts the templates carry no `hx-confirm` and serve the dialog;
  `tests/test_orders_lifecycle.py` asserts the rendered order list and the already-cancelled
  message.

## 2026-12-06 — First-owner seeding says what it decided

- Start-up now prints one line, `First-owner setup: ...`, for the result of `seed_first_owner()`,
  which was previously discarded. It distinguishes: no configuration, an owner already exists,
  settings invalid (naming the fields, never their values), the email already exists as a non-owner
  admin, the owner was created, and a database failure (`First-owner setup failed: <ExceptionType>`,
  which still stops start-up as before).
- `seed_first_owner()` returns a small `OwnerSeed` result (`code` + safe `detail`) instead of a bare
  string. Validation, hashing, the forced password change and the audit entry are unchanged; seeding
  never creates, promotes or overwrites an account it was not asked to create.
- The log line never carries a password, hash, phone number, email address, name, environment-variable
  value or connection string. `docs/admin-access.md` explains how to read each outcome.
- Tests: `tests/test_first_owner_startup.py` covers all nine situations and asserts the log is free of
  every configured value.

## 2026-12-06 — Admin access, cancellation dialog, clearer payment details

- Admin password changes now sign out every older session, on every device, and the cutoff is
  stored so a restart cannot revive an old cookie. Staff tokens are checked against it too.
- New maintenance tool `scripts/admin_password.py` lists admins and resets one password with a
  bcrypt hash, a session revocation and an audit entry. It prints no secret.
- Cancelling an order uses a Freshmart dialog (order reference, Keep order / Yes, cancel order,
  loading state, error kept on screen) instead of the browser's confirm box.
- The order confirmation shows Payment details (bank, account name, account number) and Your order
  reference as two separate cards, each with its own copy button.

## December 2026

- **New-order notifications for the manager.** When an order is committed, the shop can email the
  manager (through the existing Resend mailer) and message them on WhatsApp (Meta Cloud API). Both
  are off until configured, the dashboard says why, a broken provider can never fail an order, and
  one order notifies once. See docs/notifications.md for what has to be set up.
- **Notification outbox with retries.** New-order notifications now go through a durable per-order,
  per-channel job (pending, processing, sent, failed) claimed atomically, retried with backoff and
  surfaced to staff with a manual retry. A single provider failure or a crashed worker can no longer
  suppress the manager's message, and a sent job is never sent twice.
- **Notification outbox.** Each order event is one durable job per channel with attempts, a short
  error and a next retry time. Email carries a Resend idempotency key; WhatsApp cannot, which is
documented as the one remaining duplicate risk.
- **Show/hide password.** Every password field on the customer and admin screens has an eye button
  that reveals what was typed and masks it again. The field stays masked by default and the button
  never submits the form.

- **Pay Before Delivery can be a plain bank transfer.** A new admin setting, `monnifyOffered`,
  stops the storefront offering a Monnify one-time account and shows the store's own bank details
  instead. The gateway stays configured, so webhooks and orders that already have an account keep
  working; only the customer-facing offer stops. Pay on Delivery is unchanged.

- **Free delivery up to ₦15,000 of goods.** Delivery is charged only when the goods subtotal is
  strictly above ₦15,000; a basket of exactly ₦15,000 is still delivered free. The threshold
  looks at the goods, not the discounted total, and the area fees are unchanged. The server
  prices every order itself, the cart and checkout show FREE when nothing is due, and the home
  page FAQ explains the rule.

## Recent changes (November 2026)

- **Header icons are SVG.** Sign in, Create account, Orders, Track, Cart, Sign out and the Favourites chip use inline SVG icons that follow the text colour and look the same on every device.
- **Realistic demo pictures** for 17 products that had flat graphics: generic studio-style images with plain labels and no brand names or logos. They are demo pictures, to be replaced by real photos.
- **Up to three bank accounts** for pay-before-delivery (for example PalmPay and Opay). Checkout and the order confirmation list every account; the admin edits them under Store settings. An account saved the old single way keeps working. The audit log keeps only the last four digits.
- **Rounder info cards** on the home page (24px corners), and the cards no longer cover the scrolling ticker.
- **Stylesheets no longer go stale** after a deploy (see Performance and operations).

## Premium polish

### Look and feel
- All 28 products now have a clean, studio-style image (AI-generated, about 16 KB each) in place of the drawings. Branded items use generic packaging.
- New deeper forest green and gold palette, rounder cards, photo-first product frames, pill-shaped Add buttons.

### Shopping
- Optional WhatsApp chat button: set `WHATSAPP_NUMBER` and customers can message the store. Hidden until you set a valid number.
- Sort products by price or name. The chosen sort is kept when you switch category or search.
- A result count beside the product heading.
- Back-to-top button after scrolling.
- Clear cart button in the cart drawer.
- An info strip explaining the delivery fee, payment options and order tracking.
- Copy button for the order reference on the confirmation screen.

### Orders
- Delivery phone numbers are checked and stored in one format. `0801 234 5678`, `+234 801 234 5678` and `2348012345678` are all accepted; anything that is not a Nigerian mobile number is rejected with a clear message.
- Staff see a count of orders per status above the order list.

### Accessibility
- Skip-to-content link and visible keyboard focus outlines.
- Every dialog is announced as a labelled dialog. Focus moves into a dialog when it opens and returns to the button that opened it.
- Animations are reduced for people who ask for that in their system settings.

### Security
- A Content-Security-Policy: scripts may only load from this site, and inline scripts are blocked.
- `Permissions-Policy` and `Cross-Origin-Opener-Policy` headers.
- In production the app refuses to start with a `JWT_SECRET` shorter than 32 characters.
- Rate-limited responses include `Retry-After`, and the limiter frees memory for clients that go quiet.
- Unexpected errors return a safe message (JSON for the API, a branded page for browsers) and never show internal details.

### Performance and operations
- Optional real product photos: drop `<id>.webp` into `apps/web/static/products/` and it replaces that product's drawing.
- The Render health check now uses `/api/ready`, which runs a constant-time database ping (it no longer loads every order).
- CSS and JavaScript are re-checked with the server on every visit (the ETag makes that a cheap 304), so a deploy shows up straight away. Fonts and images are cached for a day; pages and the API are never cached.
- `/api/ready` checks that the data store answers, for monitoring.

### Search and sharing
- Page description, theme colour and share-card tags, an SVG favicon, `robots.txt`, `sitemap.xml`.
- A friendly 404 page for browsers. The API still returns JSON.

### Upgrade notes
- No database changes.
- Set `JWT_SECRET` to at least 32 characters before starting in production. See [docs/deployment.md](docs/deployment.md).
- If you add a third-party script later, allow its host in the Content-Security-Policy in `apps/api/app/main.py`.

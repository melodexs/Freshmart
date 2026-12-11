# Changelog

## 2026-12-10 — The 3D models move onto the product cards, and the whole catalogue has one

- Every one of the 28 catalogue products now has its own real `.glb` model, and the model is drawn on
  the product card itself rather than only behind a badge: a customer turns it in place, on desktop
  with a drag and on a phone with a finger, and two fingers pinch to zoom. A tap still opens the
  product, and the Add to cart button is never in the way.
- Twenty-eight cards do not mean twenty-eight renderers. One renderer draws every card into its own
  viewport and scissor rectangle on a single overlay canvas, twelve cards at a time on a desktop and
  six on a phone, with a device that is saving data, on 2G, short of memory or without WebGL keeping
  its photographs. There is no animation loop on the catalogue: frames are drawn when a card is
  turned, scrolled, resized or finished loading, so an idle grid costs nothing.
- Six products are sold under someone else's brand (Indomie, Peak Milk, Coca-Cola, Climax, Pepsi,
  Dudu). Their models are generic packs of the right type, the manifest marks them `neutral`, the
  viewer says so in as many words, and no logo, brand name or invented variant appears anywhere.
- Fixed while testing: the browser's own image drag used to swallow the pointer moves half way
  through turning a card, so a turn stopped after one step; the photograph behind a model no longer
  starts one. A disposed viewer's canvas is replaced, because a lost context cannot be revived on the
  same element.
- Fixed while testing: the slots used to be filled before the cards that scrolled away gave theirs
  back, so a customer who scrolled past the first rows found photographs at the bottom of the
  catalogue. The cards are now ranked by how much of each one is visible (two intersection bands,
  `rankCards()`) and the evictions are decided before the fills (`planCards()`).
- Tests: `apps/web/tests/product3d.test.mjs` (23) now checks that the manifest covers the catalogue
  exactly, that each product has a distinct model, that only the branded products are neutral, that a
  card's model is drawn inside that card in the canvas's bottom-up coordinates, that a card under the
  sticky header is clipped rather than moved, that the device budget refuses 3D where it cannot be
  afforded, and that the cards share one renderer.

## 2026-12-10 — Real 3D products across the storefront

- Twelve catalogue products now have real, interactive `.glb` models: a rice sack, a beans sack, a
  milk sachet, a water bottle, a yoghurt tub, tomatoes, onions, a dish soap bottle, a toilet roll, a
  detergent sachet, a bread loaf and a body spray, across six categories. Everything else keeps its
  photograph, and a product without a model never shows one.
- Every model is original geometry authored in `apps/web/scripts/build-product-models.mjs`, so there
  is no third-party asset and no licence to attribute, and no brand artwork or invented brand name is
  used. `apps/web/static/models/catalogue.json` maps product id to model, with the product name and
  category stored beside it so a wrong association fails the tests.
- A customer can turn a product through a full circle, tilt it, pinch or scroll to zoom, reset the
  view, and add it to the cart from the same panel; the viewer shows the product's real name, price
  and availability and reuses the existing cart. Cards get a 3D badge, and the homepage shows a shelf
  of four products, one per category, in one canvas.
- Three.js stays out of the first paint: 54,766 B of JavaScript before the load event, the engine
  requested afterwards, models one at a time on demand, at most two WebGL contexts, no frame loop
  once a viewer closes, and photographs for Save-Data, 2G, no-WebGL and reduced-motion visitors.
- Tests: `apps/web/tests/product3d.test.mjs` (17) covers the interaction maths, the device policy,
  the manifest against the API catalogue, and the glTF header and size of every shipped model.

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

# Changelog

## 2026-12-16 — Packaging selector for Coca-Cola, Pepsi, Malt and Desperados

- A drink whose sizes name a packaging (Bottle, Plastic, Can) now shows a Packaging row above the
  size picker. Choosing one narrows the sizes to that packaging, shows that packaging's own photo
  when there is one, and keeps the price and size label in step. Nothing reloads.
- Each packaging has its own photo slot on the product. A slot can be empty: the product photo
  stays the fallback, so no packaging ever shows a broken image or another drink's picture.
- A packaging can be listed before it has a price and a size. It then appears with a "soon" tag,
  disabled, and the page says which packagings are still coming. It cannot be selected, cannot
  replace the size list or the price, and nothing can be ordered from it: the server also refuses
  any size with no positive price. Coca-Cola, Pepsi and Malt therefore show Plastic, Bottle and
  Can while only the packaging they sell today can be bought; Desperados shows Bottle and Can,
  both buyable at N1,000.
- The product editor gained a Packaging photos block with one upload, replace and remove control
  per packaging, so editing one packaging's photo never touches another's. A packaging a size
  names always keeps its slot.
- Eight more drinks are in the product data source, all marked coming soon because no price is
  confirmed for any of them: Fanta and Sprite (Plastic, Bottle and Can each) plus Black Bullet,
  Monster Energy Drink, Hollandia Yoghurt, 5 Alive, Chivita Exotic and Orijin Bitters, which offer
  no packaging at all because nobody has confirmed theirs.
- A size can now be saved with no price. The drink is then listed, marked coming soon, shown with
  no add-to-cart control, and refused by the order API, so a drink can be listed before its price
  is agreed without inventing one.
- The generic Malt product is now **Amstel Malta**: same id `p26`, same ₦500, with the supplied
  Amstel Malta can photograph in its Can slot. The Malta Guinness and Maltina pictures are gone.
- Fanta Plastic and Orijin Bitters use the clean photographs the CEO supplied. Coca-Cola Bottle
  carries the supplied glass-bottle photograph, still coming soon because no size is priced.
  Coca-Cola Plastic now carries the CEO's clean plastic-bottle photograph. Its supplied JPEG
  carried a painted white/grey checkerboard standing in for transparency, so the grid was removed
  and the bottle composited on white, with the label left intact. The Chivita Exotic crop was widened
  from 72% to 80% so the whole carton is in frame.
- Coca-Cola, Pepsi and Malt now list Plastic, Bottle and Can, and Desperados lists Bottle and Can
  only. The eight packaging photographs supplied on 16 December are in
  `apps/web/static/products/` and fill their slots; Coca-Cola bottle and both Desperados
  packagings have no photograph yet and show the product photo. Nothing new is priced, so those
  chips stay marked soon and cannot be bought.

## 2026-12-11 — Two duplicate homepage sections removed

- The homepage no longer shows the Best sellers and New arrivals shelves. Their headings, the
  horizontal product rows and the section itself are gone; the products, prices, stock and photos
  they displayed are untouched and every one of them still appears in All products.
- The homepage no longer shows the category-chip strip above the hero. It repeated the seven
  categories that the Shop by category cards already offer, and those cards still filter the
  catalogue exactly as before. The chips were only ever rendered on the homepage, so nothing else
  loses them, and the out-of-band copy that re-rendered them after a filter change went with them.
  The hidden `activeCat` field stays, so a search or sort keeps the chosen category.
- No other section changed: header, search and sorting, hero, phrase strip, service strip, Shop by
  category, All products, Why shop with OGS, FAQ, Get in touch, footer columns, newsletter and the
  copyright line are as they were. No product, category, price, stock, order, cart, checkout or
  payment code was touched, and no data was migrated or reseeded.
- Tests: the two shelf-presentation tests now assert the shelves stay off the homepage even when
  shelf data exists (the shelf query itself is still covered), the category-card test no longer
  slices up to the removed section, and a new test checks the chip strip is gone while the seven
  category cards and the search/sort controls remain.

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

# Drink packaging variants (Phase 1)

Four brands support a packaging choice on their product page: **Coca-Cola, Pepsi, Malt and
Desperados**. The feature is built so any other drink can join by tagging its options, with no
code change.

## How a variant is modelled

A variant is an existing option with two optional extra fields, both stored in the product's
`options` JSONB. No new table, no migration, no change to existing rows:

```json
{"label": "1 plastic", "price": 500, "pack": "Plastic", "image": "/static/products/coke-1l.webp"}
```

- `pack` is `Bottle`, `Plastic` or `Can`. Anything else is refused by the admin API, so a typo
  cannot invent a packaging.
- `image` is that variant's own photo: an uploaded `/media/im…` file or a `/static/products/…`
  file. When it is empty the product photo is shown, which is what happens today because no
  packaging-specific photos have been supplied yet.
- `label` stays the size or pack size (`1 plastic`, `6 bottles`, `50cl`), so price and size keep
  their existing meaning.

Products with no `pack` on any option render exactly as before: a plain size selector, no chips.

## What the customer sees

On a supported drink's page the size picker gains a **Packaging** row of chips, only for the
packagings that drink actually sells. Choosing one narrows the sizes to that packaging, selects
its first size, swaps the photo when the variant has one, and updates the price. The size select
is the same element the cart already watched, so the cart line follows without any new plumbing.

## Cart, checkout and orders

The cart was already keyed `productId|optionIndex`, so two packagings of one drink are two lines
and never merge. Checkout posts that same pair and the server re-prices from its own catalogue.
Order lines now name the packaging: `Desperado (Can)`, or `Desperado (Can, 33cl)` when the label
is a size that does not mention the packaging. Order history therefore shows what was bought.

## Admin

The existing product editor's size rows gain a packaging dropdown and a per-size photo button.
Saving sends `pack` and `image` per option; nothing else in the editor changed.

## What is deliberately not here

- No per-variant stock: stock stays a product-level figure, which is what the four brands use
  today (`stock` empty, untracked). Per-variant stock needs an atomic decrement design of its own.
- No invented packagings: Coca-Cola and Pepsi are sold as plastic only, Malt as bottles only, and
  Desperados as bottle and can. Nothing else is shown.
- No packaging photos yet: see the missing list in the pull request. Until they arrive, a variant
  without a photo shows the product's own photo rather than a fake one.

## Where prices come from, and why two sets of numbers exist

The database is the only source of truth for prices. `apps/api/app/products.py` is a starter
list that is copied in **once**, when the catalogue is empty; `catalogue.seed_if_empty()`
returns 0 the moment any product exists, so a restart or a deploy can never restore a starter
price over a price the shop has set. That is why the repo's starter values for Coca-Cola, Pepsi
and Malt (450 / 2,400 / 4,700 / 9,200 and 500 / 2,800 / 5,500 / 10,800) are older than what the
live shop charges (500 / 3,000 / 6,000 / 12,000): the owner changed them in the admin, and the
admin's values win. A test in `tests/test_variants.py` pins this by editing a price, running the
seed again and asserting the edit survives.

The test fixtures are a third, deliberately separate set. `TEST_BOTTLE_PRICE` and
`TEST_CAN_PRICE` in `tests/test_variants.py` are synthetic: the can is priced differently from
the bottle so a test can prove the price follows the packaging. Production sells both Desperados
packagings at 1,000, and no test value is ever written to the shop.

## Packaging per brand today, and what is still needed

Read from the live catalogue on 16 December 2026, not assumed:

| Brand | Packaging the shop sells | Options as they are | Still needed before more can be offered |
|---|---|---|---|
| Coca-Cola (`p13`) | Plastic | 1/6/12/24 plastics, 500 / 3,000 / 6,000 / 12,000 | Bottle: price, size, photo. Can: price, size, photo. |
| Pepsi (`p25`) | Plastic | 1/6/12/24 plastics, 500 / 3,000 / 6,000 / 12,000 | Bottle: price, size, photo. Can: price, size, photo. |
| Malt (`p26`) | Bottle | 1/6/12/24 bottles, 500 / 2,800 / 5,500 / 10,800 | Plastic: price, size, photo. Can: price, size, photo. |
| Desperados (`desperado`) | Bottle and Can | Bottle 1,000, Can 1,000 | Can: approved photo. Both prices stay 1,000 unless the CEO changes them. |

No packaging has been added and no price has been changed. A packaging with no approved photo
shows the product's own photo, which is the current state for every variant; the moment a photo
is uploaded to that option through the admin editor, that packaging shows it.

## Cart and orders name the packaging

The cart is keyed `productId|optionIndex`, so two packagings of one drink are two lines and can
never merge. Both the cart drawer and the order line read `Packaging, size` when the size label
does not already say the packaging, so `Desperado (Can)` and `Desperado (Can, 33cl)` are
distinguishable in the cart, the order and the customer's order history.

## Admin editor

Each size row in the product editor has a packaging dropdown (No packaging, Bottle, Plastic,
Can), a photo button that uploads through the shop's own image endpoint, a thumbnail preview of
the current photo, and a cross that removes it. Editing a product that has no packaging leaves
its options exactly as they were; there are tests for that.

## The production update

Code alone changes nothing in the catalogue. The exact, unexecuted production write is written
out in `docs/drink-variants-production-update.md`, with ids, bodies, effect and rollback.

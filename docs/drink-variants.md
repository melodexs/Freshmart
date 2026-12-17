# Drink packaging variants (Phase 1)

Four brands support a packaging choice on their product page: **Coca-Cola, Pepsi, Malt and
Desperados**. The feature is built so any other drink can join by tagging its options, with no
code change.

## How a variant is modelled

A variant is an existing option that names its packaging, plus **one photo slot per packaging**
held on the product. Both live in the existing product row, so no table is added and no existing
row changes:

```json
{
  "options": [
    {"label": "1 plastic", "price": 500, "pack": "Plastic"},
    {"label": "6 plastics", "price": 3000, "pack": "Plastic"}
  ],
  "packImages": {"Bottle": "", "Plastic": "/media/imcokecan1", "Can": ""}
}
```

- `pack` is `Bottle`, `Plastic` or `Can`. Anything else is refused by the admin API, so a typo
  cannot invent a packaging.
- `packImages` is the list of packagings the shop offers, one photo slot each, and it keeps a key
  with an empty value until a photo is uploaded. A photo for Bottle never touches the Plastic or
  Can slot, and a slot exists before its photo does. Desperados lists Bottle and Can only, so it
  never shows a plastic chip.
- A packaging can be listed before it has a price and a size. It then shows as a coming chip: it
  cannot be selected, cannot replace the size list or the price, and nothing can be ordered from
  it. Only a packaging with a priced size is buyable, which is also enforced on the server: an
  option with no positive price is refused when an order is placed.
- `label` stays the size or pack size (`1 plastic`, `6 bottles`, `50cl`), so price and size keep
  their existing meaning.

Products with no `pack` on any option render exactly as before: a plain size selector, no chips,
and their `packImages` slots sit empty and unused.

### Which photo a variant shows

In order: the packaging's own slot (`packImages[pack]`), then a photo on the size itself
(`options[].image`, the older per-size field, still honoured), then the product's own photo. So a
packaging with no photograph of its own falls back to the product photo rather than to a broken
image or someone else's picture.

In PostgreSQL the slots live in a new `pack_images` JSONB column, added with
`ALTER TABLE products ADD COLUMN IF NOT EXISTS pack_images JSONB NOT NULL DEFAULT '{}'`. That
statement runs with the other additive column statements when the app starts, so existing rows
get an empty object and keep rendering exactly as they do now. Nothing is backfilled and no row is
rewritten.


### The approved matrix, as of 17 December 2026

| Drink | Chips | Buyable now | Coming soon |
|---|---|---|---|
| Coca-Cola | Plastic, Bottle, Can | Plastic | Bottle, Can |
| Pepsi | Plastic, Bottle, Can | Plastic | Bottle, Can |
| Amstel Malta (`p26`) | Plastic, Bottle, Can | Bottle | Plastic, Can |
| Desperados | Bottle, Can | Bottle, Can | none |
| Fanta | Plastic, Bottle, Can | nothing: no price is confirmed | all three |
| Sprite | Plastic, Bottle, Can | nothing: no price is confirmed | all three |
| Black Bullet, Monster Energy Drink, Hollandia Yoghurt, 5 Alive, Chivita Exotic, Orijin Bitters | no packaging chips: packaging is unconfirmed | nothing | the whole drink |

Photographs in use, one per packaging, each in its own slot and nowhere else:

- Coca-Cola: `p13-plastic.webp`, `p13-bottle.webp`, `p13-can.webp`.
- Pepsi: `p25-plastic.webp`, `p25-bottle.webp`, `p25-can.webp`.
- Amstel Malta: `p26-can.webp` only.
- Fanta: `fanta-plastic.webp`, `fanta-bottle.webp`, `fanta-can.webp`.
- Sprite: `sprite-plastic.webp`, `sprite-bottle.webp`, `sprite-can.webp`.
- Black Bullet, Hollandia Yoghurt, 5 Alive, Chivita Exotic and Orijin Bitters: their own product
  photograph. Monster Energy Drink has branded marketing artwork, labelled as promotional artwork
  and never described as product photography.
- Desperados is a real catalogue record in this branch (`desperado`, Drinks & Dairy), restored
  from the live shop with its Bottle and Can at ₦1,000 each and no Plastic at all. It carries the
  shop's own product photograph and no packaging photographs yet, so both slots stay empty.

Empty slots fall back to the product photograph on purpose: Amstel Malta Bottle and Plastic, which
is why the selling Amstel Malta page shows the product photo. The Coca-Cola plastic picture was
replaced on 17 December with the CEO's clean bottle after the watermarked one was withdrawn, and
the three mixed-brand Malt pictures are gone for good: `p26` is **Amstel Malta**, keeps its id and
its ₦500, and carries only the Amstel Malta can photograph.

### A drink listed before its price is confirmed

A size can be saved with no price at all. The drink then appears in the shop marked **Coming
soon**, its page says "Price to be confirmed", it has no add-to-cart control, and the order API
refuses every one of its sizes. That is how Fanta and Sprite will be listed if the CEO wants them
visible before their prices are agreed; nothing is priced on their behalf.

## What the customer sees

On a supported drink's page the size picker gains a **Packaging** row of chips, one for each
packaging the shop lists for that drink. A packaging that has no priced size yet is shown with a
"soon" tag, disabled, and a line under the row says which packagings are still coming.

Choosing a buyable packaging narrows the sizes to that packaging, selects its first size, swaps
the photo when the variant has one, and updates the price. The page opens on the first buyable
packaging, so a drink whose first chip is still coming still opens on something it sells. The size
select is the same element the cart already watched, so the cart line follows without new plumbing.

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

**Packaging photos** is its own block in the product editor: one row each for Bottle, Plastic and
Can, with a thumbnail preview, an Upload (or Replace) button and a cross to remove it. Each row
writes only its own slot, so uploading a Can photo leaves the Bottle and Plastic photos exactly as
they were. A row with no photo says "No photo yet" and keeps its slot ready for a later upload;
nothing is shown to a customer until a photo is actually there.

Below it, each size row still has a packaging dropdown (No packaging, Bottle, Plastic, Can), a
photo button for that individual size and a cross to remove it. The size photo is the older,
narrower field and is only used when the packaging has no photo of its own. Editing a product that
has no packaging leaves its options exactly as they were; there are tests for that.

## The production update

Code alone changes nothing in the catalogue. The exact, unexecuted production write is written
out in `docs/drink-variants-production-update.md`, with ids, bodies, effect and rollback.

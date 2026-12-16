# Proposed production data update for drink packaging

**Status: not executed. Awaiting the CEO's approval.** Nothing here has been written to
production, and no database was opened.

PR #42 changes code only. The four drinks already exist in the catalogue with the options the
shop actually sells, so the only write needed is to tag each existing option with the packaging
it already is. No new option, price, size, stock or photo is proposed.

## The four products, by their exact production ids

| Product | id | Current options (label to price) | Proposed `pack` |
|---|---|---|---|
| Coca-Cola | `p13` | 1 plastic 500 · 6 plastics 3,000 · 12 plastics 6,000 · 24 plastics 12,000 | `Plastic` on all four |
| Pepsi | `p25` | 1 plastic 500 · 6 plastics 3,000 · 12 plastics 6,000 · 24 plastics 12,000 | `Plastic` on all four |
| Malt | `p26` | 1 bottle 500 · 6 bottles 2,800 · 12 bottles 5,500 · 24 bottles 10,800 | `Bottle` on all four |
| Desperados | `desperado` | Bottle 1,000 · Can 1,000 | `Bottle` and `Can` |

Prices, labels, compare-at prices, stock (untracked on all four), photos, `active`, `featured`
and `sort` stay exactly as they are.

## The calls, one per product

`PUT /api/store/admin/products/{id}` with the product's current fields and its options repeated
with the pack added. Coca-Cola:

```json
{
  "id": "p13",
  "name": "Coca-Cola",
  "cat": "Drinks & Dairy",
  "emoji": "🥤",
  "image": "/media/imd3bbe98b979f4546",
  "options": [
    {"label": "1 plastic", "price": 500, "pack": "Plastic"},
    {"label": "6 plastics", "price": 3000, "pack": "Plastic"},
    {"label": "12 plastics", "price": 6000, "pack": "Plastic"},
    {"label": "24 plastics", "price": 12000, "pack": "Plastic"}
  ]
}
```

Pepsi (`p25`) is the same body with `"name": "Pepsi"` and `"image": "/media/imf6fc10a9db86c4fe"`.
Malt (`p26`):

```json
{
  "id": "p26",
  "name": "Malt",
  "cat": "Drinks & Dairy",
  "emoji": "🍺",
  "image": "/media/im561ac3369975fa73",
  "options": [
    {"label": "1 bottle", "price": 500, "pack": "Bottle"},
    {"label": "6 bottles", "price": 2800, "pack": "Bottle"},
    {"label": "12 bottles", "price": 5500, "pack": "Bottle"},
    {"label": "24 bottles", "price": 10800, "pack": "Bottle"}
  ]
}
```

Desperados (`desperado`):

```json
{
  "id": "desperado",
  "name": "Desperado",
  "cat": "Drinks & Dairy",
  "image": "/media/im7c1970b8cfa986a5",
  "options": [
    {"label": "Bottle", "price": 1000, "pack": "Bottle"},
    {"label": "Can", "price": 1000, "pack": "Can"}
  ]
}
```

The existing photo is repeated in each body on purpose. An update that leaves the photo out
keeps the current one (there is a test for that), but naming it makes the change auditable.

## What this update does and does not do

- Writes: one `options` array per product, gaining a `pack` key on options that already exist.
- Does not touch: names, prices, labels, sizes, compare-at prices, stock, photos, categories,
  the other 38 products, customers, orders, carts, payments or delivery settings.
- No duplicates: every option keeps its own label and index, so nothing is added or merged.
- Order history is unaffected: orders keep their own line snapshots and never read a product's
  options again.

## Rollback

Repeat the same four calls with the `pack` key removed. `pack` is optional everywhere, so a
product with no packs renders exactly as it does today, with the plain size picker. No schema
change, no migration and no data loss either way.

## What this update will NOT make visible yet

Coca-Cola, Pepsi and Malt will each show one packaging chip, because one is all the shop sells
today. Desperados will show Bottle and Can. Extra packagings need, from the CEO, a price, a size
and an approved photo before they can be offered; see the table in `docs/drink-variants.md`.

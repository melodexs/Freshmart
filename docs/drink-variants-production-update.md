# Proposed production data update for drink packaging

**Status: not executed. Awaiting the CEO's approval.** Nothing here has been written to
production, no database was opened and no request has been sent to the admin API.

PR #42 changes code only. The four drinks already exist with the options the shop sells, so the
only write needed is to tag each existing option with the packaging it already is. No new
option, price, size, stock or photo is proposed.

## The four products, by their exact production ids

Read from the live catalogue on 16 December 2026, not from the repo's starter list.

| Product | id | Options as they are now (label to price) | Proposed `pack` |
|---|---|---|---|
| Coca-Cola | `p13` | 1 plastic 500 · 6 plastics 3,000 · 12 plastics 6,000 · 24 plastics 12,000 | `Plastic` on all four |
| Pepsi | `p25` | 1 plastic 500 · 6 plastics 3,000 · 12 plastics 6,000 · 24 plastics 12,000 | `Plastic` on all four |
| Malt | `p26` | 1 bottle 500 · 6 bottles 2,800 · 12 bottles 5,500 · 24 bottles 10,800 | `Bottle` on all four |
| Desperados | `desperado` | Bottle 1,000 · Can 1,000 | `Bottle` and `Can` |

All four are `active: true`, `featured: false`, `stock: null`, with empty `sub`, `brand` and
`description`. Pepsi carries the emoji 🥤; the other three have none. Their photos are the
`/media/...` paths below. None has a compare-at price.

## The calls, one per product

`PUT /api/store/admin/products/{id}`. Every field is repeated exactly as it is today, so the
only difference between the request and the current record is the `pack` key. Omitting a field
is not safe: the validator rebuilds the product from the body, so a missing `emoji` clears the
emoji, a missing `description` clears the description and a missing `active` would re-activate
a hidden product.

Coca-Cola, `p13`:

```json
{
  "id": "p13",
  "name": "Coca-Cola",
  "cat": "Drinks & Dairy",
  "sub": "",
  "brand": "",
  "emoji": "",
  "description": "",
  "image": "/media/imd3bbe98b979f4546",
  "stock": null,
  "active": true,
  "featured": false,
  "sort": 12,
  "options": [
    {
      "label": "1 plastic",
      "price": 500,
      "pack": "Plastic"
    },
    {
      "label": "6 plastics",
      "price": 3000,
      "pack": "Plastic"
    },
    {
      "label": "12 plastics",
      "price": 6000,
      "pack": "Plastic"
    },
    {
      "label": "24 plastics",
      "price": 12000,
      "pack": "Plastic"
    }
  ],
  "packImages": {
    "Bottle": "",
    "Plastic": "",
    "Can": ""
  }
}
```

Pepsi, `p25`:

```json
{
  "id": "p25",
  "name": "Pepsi",
  "cat": "Drinks & Dairy",
  "sub": "",
  "brand": "",
  "emoji": "🥤",
  "description": "",
  "image": "/media/imf6fc10a9db86c4fe",
  "stock": null,
  "active": true,
  "featured": false,
  "sort": 24,
  "options": [
    {
      "label": "1 plastic",
      "price": 500,
      "pack": "Plastic"
    },
    {
      "label": "6 plastics",
      "price": 3000,
      "pack": "Plastic"
    },
    {
      "label": "12 plastics",
      "price": 6000,
      "pack": "Plastic"
    },
    {
      "label": "24 plastics",
      "price": 12000,
      "pack": "Plastic"
    }
  ],
  "packImages": {
    "Bottle": "",
    "Plastic": "",
    "Can": ""
  }
}
```

Malt, `p26`:

```json
{
  "id": "p26",
  "name": "Malt",
  "cat": "Drinks & Dairy",
  "sub": "",
  "brand": "",
  "emoji": "",
  "description": "",
  "image": "/media/im561ac3369975fa73",
  "stock": null,
  "active": true,
  "featured": false,
  "sort": 25,
  "options": [
    {
      "label": "1 bottle",
      "price": 500,
      "pack": "Bottle"
    },
    {
      "label": "6 bottles",
      "price": 2800,
      "pack": "Bottle"
    },
    {
      "label": "12 bottles",
      "price": 5500,
      "pack": "Bottle"
    },
    {
      "label": "24 bottles",
      "price": 10800,
      "pack": "Bottle"
    }
  ],
  "packImages": {
    "Bottle": "",
    "Plastic": "",
    "Can": ""
  }
}
```

Desperados, `desperado`:

```json
{
  "id": "desperado",
  "name": "Desperado",
  "cat": "Drinks & Dairy",
  "sub": "",
  "brand": "",
  "emoji": "",
  "description": "",
  "image": "/media/im7c1970b8cfa986a5",
  "stock": null,
  "active": true,
  "featured": false,
  "sort": 0,
  "options": [
    {
      "label": "Bottle",
      "price": 1000,
      "pack": "Bottle"
    },
    {
      "label": "Can",
      "price": 1000,
      "pack": "Can"
    }
  ],
  "packImages": {
    "Bottle": "",
    "Plastic": "",
    "Can": ""
  }
}
```

Desperados keeps both packagings at ₦1,000. The two prices are equal today and this update does
not change either of them.

## How each requirement is met

- **Targets only these four.** Each call names one of `p13`, `p25`, `p26`, `desperado`. No other
  id appears, and a `PUT` cannot create a product: an unknown id answers 404.
- **Preserves every option, size and price.** Each `options` array repeats the same labels, in
  the same order, with the same prices. No label or price is edited.
- **Preserves stock and photos.** `stock: null` and the current `/media/...` path are sent
  explicitly, so nothing is cleared.
- **Adds only packaging.** The added keys are `pack` on options that already exist and
  `packImages` holding three empty slots (`Bottle`, `Plastic`, `Can`) so a photo can be uploaded
  for a packaging later without another write. No photo is supplied by this update: every slot
  starts empty and the product photo keeps showing.
- **Cannot duplicate.** Nothing is appended to any array, and the validator replaces the
  product's options wholesale, so a repeat run leaves the same four or two options.
- **Touches nothing else.** No customer, order, cart, payment, delivery or category record is
  read or written by this call.

## Rollback

Repeat the same four calls with `pack` removed from each option and `packImages` left out. `pack` is optional everywhere,
so a product without packs renders exactly as it does today with the plain size picker. No
schema change, no migration and no data loss in either direction.

The safer rollback is to re-send the current record untouched: capture the four products with
`GET /api/store/admin/products` before the change, then `PUT` those captured bodies back.

## What this update will NOT make visible yet

Coca-Cola, Pepsi and Malt will each show a single packaging chip, because one is all the shop
sells today. Desperados will show Bottle and Can. Extra packagings need a price, a size and an
approved photo from the CEO before they can be offered; see the table in `docs/drink-variants.md`.

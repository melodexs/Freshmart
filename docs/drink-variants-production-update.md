# Proposed production data update for drink packaging

**Status: not executed. Awaiting the CEO's approval.** Nothing here has been written to
production, no database was opened and no request has been sent to the admin API.

PR #42 changes code only. The four drinks already exist with the options the shop sells, so the
only write needed is to tag each existing option with the packaging it already is, and to list the
packagings the CEO approved for that drink. No new option, price, size, stock or photo is
proposed: a packaging that is listed but not priced shows as coming and cannot be bought.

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
    "Plastic": "",
    "Bottle": "",
    "Can": "/static/products/p13-can.webp"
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
    "Plastic": "/static/products/p25-plastic.webp",
    "Bottle": "/static/products/p25-bottle.webp",
    "Can": "/static/products/p25-can.webp"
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
    "Plastic": "",
    "Bottle": "",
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
  `packImages`, the list of packagings the drink offers, one empty photo slot each: `Plastic`,
  `Bottle`, `Can` for Coca-Cola, Pepsi and Malt, `Bottle` and `Can` only for Desperados. No photo
  is supplied by this update, so every slot starts empty and the product photo keeps showing.
- **No price, size or stock is invented.** Coca-Cola, Pepsi and Malt gain two listed packagings
  each, and Desperados keeps the two it sells. Only a packaging with a priced size can be bought,
  so the newly listed ones appear as "coming" and no order can include them.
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

## What the customer will see after this update

| Drink | Chips shown | Buyable today | Shown as coming |
|---|---|---|---|
| Coca-Cola | Plastic, Bottle, Can | Plastic | Bottle, Can |
| Pepsi | Plastic, Bottle, Can | Plastic | Bottle, Can |
| Amstel Malta | Plastic, Bottle, Can | Bottle | Plastic, Can |
| Desperados | Bottle, Can | Bottle, Can | none |

A coming chip is visible but disabled: it cannot be selected, it never replaces the size list or
the price, and nothing can be added to the cart from it. It carries no size and no price, so
there is nothing to buy and nothing to invent. Every chip keeps its own photo slot, empty until
an approved photograph is uploaded, and the product photo stays the fallback.

### What is installed, what is still missing, and what was withdrawn

On 17 December the CEO withdrew the watermarked Coca-Cola plastic photograph and the
creator-marked malt can photograph, and settled the brand question: `p26` is **Amstel Malta**. The
Coca-Cola plastic picture was then replaced with a clean photograph, and the Amstel Malta can
photograph was supplied, so both are in place. The three malt pictures that were three different
brands (Malta Guinness bottle, Maltina plastic, Amstel Malta can) are gone; only the Amstel Malta
can is used, because one product cannot wear three brands.

| Packaging | Photograph | Price and size |
|---|---|---|
| Coca-Cola Plastic | supplied (`p13-plastic.webp`) | live, ₦450 to ₦9,200 |
| Coca-Cola Bottle | supplied (`p13-bottle.webp`) | **missing** |
| Coca-Cola Can | supplied (`p13-can.webp`) | **missing** |
| Pepsi Plastic | supplied (`p25-plastic.webp`) | live, ₦450 to ₦9,200 |
| Pepsi Bottle | supplied (`p25-bottle.webp`) | **missing** |
| Pepsi Can | supplied (`p25-can.webp`) | **missing** |
| Amstel Malta Plastic | missing, product photo shows | **missing** |
| Amstel Malta Bottle | missing, product photo shows | live, ₦500 to ₦10,800 |
| Amstel Malta Can | supplied (`p26-can.webp`) | **missing** |
| Desperados Bottle | product photo (`desperado.webp`), no packaging photo | live, ₦1,000 |
| Desperados Can | product photo (`desperado.webp`), no packaging photo | live, ₦1,000 |

A coming-soon chip is disabled, so its photograph is visible in the admin editor but not to a
customer until that packaging has a priced size. Nothing is borrowed or invented to fill a gap.

When a price and size are approved, the size is added to the product as a normal option carrying
that packaging; the chip turns buyable with no further code change. When a photograph arrives it
goes into that packaging's slot.

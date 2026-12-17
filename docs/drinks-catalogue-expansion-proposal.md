# Proposed: the eight drinks the CEO named, and what each one needs

**Status: not executed. Nothing here has been written to production.** Read the live catalogue on
17 December 2026 with a plain `GET /api/products`: 42 products, and **none of the eight drinks
below is in it.** So there is no existing production row to extend, no packaging to inspect, and
nothing to correct.

**Update, 17 December (second):** all eight drinks are now real products in
`apps/api/app/products.py`, the application's product data source: `fanta`, `sprite`,
`black-bullet`, `monster-energy`, `hollandia-yoghurt`, `5-alive`, `chivita-exotic` and
`orijin-bitters`, each in Drinks & Dairy, each returned by `GET /api/products`, each in the shop
grid, each with a product page and each editable in the admin editor. None carries a price, so all
eight are marked Coming soon, cannot be added to a cart and are refused by the order API. Fanta and
Sprite carry the three confirmed packagings; the other six carry none.

**Update, 17 December:** Fanta and Sprite are now listed in the repo's starter catalogue
(`apps/api/app/products.py`) as drinks with no price on any packaging. Their three packaging
slots exist, five of their six photographs are in place, and both show in the shop marked
**Coming soon** with no add-to-cart control and no way to order them. Nothing was priced. The
starter catalogue only fills an empty database, so **production still has neither drink**: adding
them there is a production write that needs the CEO's approval, and the bodies are below.

The other six drinks remain absent everywhere: no product row, no packaging, no price.

## What the live catalogue says about each drink

| Drink | In the catalogue? | Packaging information available | Price or size available |
|---|---|---|---|
| Fanta | `fanta` | CEO confirmed Bottle, Plastic, Can; slots and photos in place | none |
| Sprite | `sprite` | CEO confirmed Bottle, Plastic, Can; slots and photos in place | none |
| Black Bullet | `black-bullet` | none confirmed, so no packaging offered | none |
| Monster Energy Drink | `monster-energy` | none confirmed, so no packaging offered | none |
| Hollandia Yoghurt | `hollandia-yoghurt` | none confirmed, so no packaging offered | none |
| 5 Alive | `5-alive` | none confirmed, so no packaging offered | none |
| Chivita Exotic | `chivita-exotic` | none confirmed, so no packaging offered | none |
| Orijin Bitters | `orijin-bitters` | none confirmed, so no packaging offered | none |

These rows live in the repo, not in production. Production already holds 42 products, and the
starter list only fills an empty database, so nothing here reaches the live shop until the CEO
approves adding the drinks there through the admin API.

For the six without confirmed packaging, no packaging option has been added anywhere: not to the
seed, not to a proposal body, not to a test fixture. Their photographs are staged in
`apps/web/static/products/coming/` and referenced by nothing.

## What Fanta and Sprite look like now

Both are in the starter catalogue in exactly this shape, so their pages can be seen today. A size
saved with no price is listed, marked Coming soon, disabled, and refused by the order API, so the
same body can be created now and priced later, one size at a time:

```json
"packImages": {"Plastic": "", "Bottle": "", "Can": ""},
"options": [
  {"label": "1 plastic", "pack": "Plastic", "price": "<CEO to confirm>"},
  {"label": "1 bottle",  "pack": "Bottle",  "price": "<CEO to confirm>"},
  {"label": "1 can",     "pack": "Can",     "price": "<CEO to confirm>"}
]
```

That is the only way to show these drinks without inventing a naira figure. Their photographs are
`fanta-bottle.webp`, `fanta-can.webp`, `sprite-bottle.webp`, `sprite-can.webp` and
`sprite-plastic.webp`; Fanta Plastic has none because the supplied picture carried a credit mark.

## The exact production bodies, once prices are agreed

`PUT` is not right here: these are new drinks, so it is `POST /api/store/admin/products` with a
staff key. The packaging, slots and photographs are already decided; only the prices and volumes
are blank. Do not execute these until the numbers are filled in.

```json
{
  "id": "fanta",
  "name": "Fanta",
  "cat": "Drinks & Dairy",
  "emoji": "🍊",
  "packImages": {
    "Plastic": "",
    "Bottle": "/static/products/fanta-bottle.webp",
    "Can": "/static/products/fanta-can.webp"
  },
  "options": [
    {"label": "Plastic", "pack": "Plastic", "price": "<CEO to confirm>"},
    {"label": "Bottle", "pack": "Bottle", "price": "<CEO to confirm>"},
    {"label": "Can", "pack": "Can", "price": "<CEO to confirm>"}
  ]
}
```

```json
{
  "id": "sprite",
  "name": "Sprite",
  "cat": "Drinks & Dairy",
  "emoji": "🥤",
  "packImages": {
    "Plastic": "/static/products/sprite-plastic.webp",
    "Bottle": "/static/products/sprite-bottle.webp",
    "Can": "/static/products/sprite-can.webp"
  },
  "options": [
    {"label": "Plastic", "pack": "Plastic", "price": "<CEO to confirm>"},
    {"label": "Bottle", "pack": "Bottle", "price": "<CEO to confirm>"},
    {"label": "Can", "pack": "Can", "price": "<CEO to confirm>"}
  ]
}
```

A size whose price is left out entirely is accepted and shown as Coming soon, so the same body can
be created now and priced size by size later. The photographs above ship with the code, so they
work the moment this branch is deployed.


## The Malt correction — settled: Amstel Malta

On 17 December the CEO settled the brand: **Amstel Malta**. `p26` is renamed from "Malt" to
"Amstel Malta" in the branch, keeps its id and its ₦500, and its Can slot carries the supplied
Amstel Malta can photograph. No Malta Guinness or Maltina picture or reference remains. No bottle
or plastic Amstel Malta photograph exists yet, so those two slots stay empty and the product's own
picture shows. Production `p26` is untouched and still says "Malt".

The original analysis that led to this is kept below for the record.

## The Malt correction

`p26` is a single product called **Malt** at ₦500 a bottle, and the shop has no record of which
brand that is. The three photographs supplied for it were Malta Guinness, Maltina and Amstel Malta:
three different brands, three different prices in the market, sold by three different companies.

The safest correction, and the one in this branch, is to claim nothing: all three malt packaging
slots are empty, the three photographs are deleted from the repo, and the product keeps the generic
product photo it already had. No production record is renamed, repriced or split.

If the store does sell specific brands, the correct shape is one product per brand, each with its
own id, its own price and its own photographs, for example `malta-guinness`, `maltina` and
`amstel-malta`, each offering Bottle, Can and Plastic only where that brand actually sells it. That
needs three prices from the CEO and one brand's own photographs; until then nothing is created,
because creating it would mean inventing a price and a brand identity.

## What is needed from the CEO before any of this can be executed

For each of the eight: a price, and the size or volume each packaging holds. For Fanta and Sprite
the packaging is already confirmed, so only the prices and volumes are outstanding. For the other
six, please also say which packaging each is sold in, or say "one option only" and give it a
label.

Also needed:

- A clean photograph of Fanta Plastic: the supplied one carried a "CORAL PICTURE" credit mark.
- A genuine photograph of Orijin Bitters: the attachment was a screenshot of a Google Images
  result page.
- Confirmation of which malt brand the shop sells, so one brand's photographs can replace the
  three withdrawn ones (Malta Guinness, Maltina, Amstel Malta).
- Replacements for the watermarked Coca-Cola plastic photograph and the creator-marked malt can
  photograph, both withdrawn on 17 December.

## Why the products are not simply created now

Three separate rules stop it, and all three are the CEO's own: do not invent a price, a size, a
volume or stock; do not perform production database writes; do not invent packaging for the six
drinks whose packaging is unconfirmed. A product row with a made-up naira figure would break the
first, and a product row in production would break the second.

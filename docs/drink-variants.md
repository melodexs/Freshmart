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

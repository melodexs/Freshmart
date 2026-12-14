# Bakery bread photos, ready for the catalogue

Nine bread photos supplied by the owner on 14 December 2026, prepared for the Bakery
category. **The images are in the repository; the products themselves are not created yet.**
A product row needs a size label and a price, and those have not been supplied, so nothing
was invented to fill the gap. See "Still needed" below.

## The nine breads, in the order the owner listed them

| No. | Product name (exact) | Product id | Category | Image | 400px twin | Price | Stock |
|----:|----------------------|------------|----------|-------|------------|-------|-------|
| 1 | Blisco Coconut Bread | `blisco-coconut-bread` | Bakery | `blisco-coconut-bread.webp` | `blisco-coconut-bread-400.webp` | awaited | awaited |
| 2 | Jumbo Bread | `jumbo-bread` | Bakery | `jumbo-bread.webp` | `jumbo-bread-400.webp` | awaited | awaited |
| 3 | Iruka Jumbo Bread | `iruka-jumbo-bread` | Bakery | `iruka-jumbo-bread.webp` | `iruka-jumbo-bread-400.webp` | awaited | awaited |
| 4 | Home Master Jumbo | `home-master-jumbo` | Bakery | `home-master-jumbo.webp` | `home-master-jumbo-400.webp` | awaited | awaited |
| 5 | De-Nest Family Bread | `de-nest-family-bread` | Bakery | `de-nest-family-bread.webp` | `de-nest-family-bread-400.webp` | awaited | awaited |
| 6 | Blisco Jumbo Bread | `blisco-jumbo-bread` | Bakery | `blisco-jumbo-bread.webp` | `blisco-jumbo-bread-400.webp` | awaited | awaited |
| 7 | Big Bite Bread | `big-bite-bread` | Bakery | `big-bite-bread.webp` | `big-bite-bread-400.webp` | awaited | awaited |
| 8 | Golden Palm Bread | `golden-palm-bread` | Bakery | `golden-palm-bread.webp` | `golden-palm-bread-400.webp` | awaited | awaited |
| 9 | Our Favourite Bread | `our-favourite-bread` | Bakery | `our-favourite-bread.webp` | `our-favourite-bread-400.webp` | awaited | awaited |

Names are exactly as supplied. The product id is derived from the name and is the only
thing added by us: it has to be lowercase letters, numbers, `-` or `_`, and it is what the
storefront uses to find the photo (`<id>.webp`).

## How the photos were prepared

- The original photos are untouched: nothing was cropped, retouched or recoloured.
- Each photo is 768 x 1024, portrait. The cards are square and crop whatever does not fit,
  so each photo was centred on a white square canvas first. The whole loaf stays visible and
  the photo keeps its own proportions; the white bands are the only added pixels.
- Saved as WebP at 800 x 800 (`<id>.webp`) and 400 x 400 (`<id>-400.webp`), the same shape and
  sizes as the existing product photos. The largest is 62 KB, well under the 120 KB the tests
  allow.

## Still needed before the products can be created

1. A size or weight label and a price in naira for each bread, for example `1 Loaf - 1500`.
   The schema needs at least one size with a whole-number price; up to 12 sizes are allowed.
2. Whether stock is tracked, and if so how many of each. The two breads already in the shop
   do not track stock, so "not tracked" is the default if you prefer.

## Why there are no product rows in this change

Products live in the database, not in the code: `apps/api/app/products.py` is only copied in
once, when the catalogue is empty. The established way to add a product is the admin API
(`POST /api/store/admin/products`, photos through `POST /api/store/admin/images`), which is a
database write. So this change ships the photos and this list, and the rows get created after
the owner approves, either in `/admin` or through the admin API.

Nothing else was touched: no existing product, price, stock, category, customer, order, cart,
checkout or payment setting.

## Duplicate check

The Bakery category currently holds **Texas Bread** (1 Loaf, N1,500) and **Bread**
(Small loaf, N350). None of the nine names above repeats either of them, and none repeats
another product in the catalogue.

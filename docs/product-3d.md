# 3D products

The storefront can show a real, interactive 3D model of a product: turn it through a full circle,
tilt it, zoom in, reset the view, and add it to the cart from the same panel. Models are binary glTF
(`.glb`), rendered with Three.js, and they are an enhancement over the product photograph, never a
replacement for it.

## What is modelled today

Twelve products, one per shape family, across six categories. Everything else keeps its photograph.

| Product | Id | Category | Model | Shape |
| --- | --- | --- | --- | --- |
| Local Rice | `p1` | Foodstuff | `rice-sack.glb` | woven sack with a folded, stitched top |
| Beans (Oloyin) | `p4` | Foodstuff | `beans-sack.glb` | sack with a window of beans |
| Peak Milk | `p11` | Drinks & Dairy | `milk-sachet.glb` | crimped sachet |
| Bottled Water | `p12` | Drinks & Dairy | `water-bottle.glb` | PET bottle, ribbed ring, screw cap |
| Fresh Yoghurt | `p14` | Drinks & Dairy | `yoghurt-tub.glb` | tapered tub with a foil lid |
| Fresh Tomatoes | `p15` | Fresh Produce | `tomatoes.glb` | three tomatoes with calyxes |
| Onions | `p16` | Fresh Produce | `onions.glb` | three onions with papery necks |
| Dish Soap | `p19` | Household | `dish-soap.glb` | bottle with a pump head |
| Toilet Rolls | `p20` | Household | `toilet-roll.glb` | roll with a cardboard core |
| Detergent Powder | `p21` | Household | `detergent-sachet.glb` | crimped sachet with a colour block |
| Bread | `p23` | Bakery | `bread-loaf.glb` | scored, domed loaf |
| Perfumes | `p28` | Beauty & Personal Care | `body-spray.glb` | aerosol can with a cap |

## Where the models come from

Every model is **original geometry authored for this project**, in
`apps/web/scripts/build-product-models.mjs`, and exported to `.glb` by that script. The assets are
therefore owned by the project (CC0-1.0 as far as this repository is concerned) and carry no
third-party licence obligations.

No external model was downloaded, so there is no third-party attribution to make. No brand artwork,
logo or invented brand name is used: the models depict the **packaging shape, colour and proportion**
of the product type, with plain colour blocks where a real pack carries printed artwork. The
product's actual name, price, stock and description are never baked into the model; they stay in the
database and are rendered by the page around it.

If a product has no approved model, the storefront shows its photograph. A model is never shown for
a product it was not built for: the manifest stores the product name and category next to the id, and
`apps/web/tests/product3d.test.mjs` fails if either stops matching `apps/api/app/products.py`.

## The manifest

`apps/web/static/models/catalogue.json` is the only mapping between products and models. It is a
static file, served with the other static assets, and fetched once per page load (about 4 KB).

```json
{
  "product": "p12",
  "productName": "Bottled Water",
  "category": "Drinks & Dairy",
  "src": "/static/models/water-bottle.glb",
  "bytes": 35760,
  "accent": "#e6f3fb",
  "spin": 0.2,
  "licence": "Original geometry authored for this project (CC0-1.0). No third-party assets, no brand artwork.",
  "source": "apps/web/scripts/build-product-models.mjs"
}
```

Adding a model never requires touching the viewer:

1. Add a builder to `scripts/build-product-models.mjs` and an entry to its `MODELS` table, using the
   product's catalogue id and exact name.
2. Run `npm run models`. The script writes the `.glb` files and regenerates `catalogue.json`.
3. Run `npm test`; the manifest tests check the id, name and category against the API catalogue and
   the glTF header of every file.

Nothing else changes: the badge, the viewer and the shelf all read the manifest.

## How it is rendered

- **Engine**: Three.js (bundled locally, no CDN) in `apps/web/src/product3d.ts`, built to
  `static/js/product3d.js` by `npm run build`. 618 KB minified, requested only when 3D is actually
  used, never during the first paint.
- **Loader**: `static/js/product3d-loader.js`, about 10 KB of plain JavaScript, added to every page.
  It fetches the manifest, marks the products that have a model, and loads the engine on the first
  tap or when the homepage shelf scrolls into view.
- **Viewer**: a dialog with the canvas, the product name, price, availability, Add to cart, Reset
  view and a close control. Drag turns the model, two fingers pinch to zoom, the wheel zooms, the
  arrow keys turn and tilt, `+` and `-` zoom, `R` resets, Escape closes.
- **Cards**: a `3D` badge on the photograph of every product that has a model. The badge is the
  affordance; the photograph stays underneath, so the card keeps its price, stock and Add to cart.
- **Homepage shelf**: four products, one per category, in a single canvas under the hero. Drag turns
  the shelf; each label links to its product page.

## Performance

- The engine is never part of the first paint: measured at 265 ms to the load event with 54,766 B of
  JavaScript, and the engine requested at 1159 ms, after the page is usable.
- Models load on demand, one at a time, and only for the product being viewed. The shelf loads four,
  one after another, and only once it is on screen; on a 390 × 844 phone the engine and models are
  not fetched at all until the shelf is scrolled into view.
- At most two WebGL contexts exist at once (the shelf and the viewer). Opening and closing twelve
  viewers in a row leaves two canvases in the document.
- Every frame loop stops when its viewer closes, when the surface leaves the viewport, and when the
  document is hidden; a closed viewer draws nothing (measured: 0 draw calls).
- Models are cached in an LRU of six parsed scenes and cloned per viewer, so geometry and materials
  are shared. A disposed viewer releases its renderer and its WebGL context, and each visit gets a
  fresh canvas, because a lost context cannot be revived on the same element.
- Reduced motion: the model is drawn still, without the idle turn, and stays draggable.
- No WebGL, Save-Data or a 2G connection: the loader does nothing, and every product keeps its
  photograph.

## Known limitations

- Twelve of twenty-eight catalogue products have a model. The rest show photographs, as intended for
  a pilot.
- Models are stylised, unbranded representations of the packaging type, not reproductions of a
  specific manufacturer's pack. Turning a real branded pack into a model would need the brand's
  artwork and permission, and is a decision for the store, not something to invent.
- Geometry is deliberately simple (no textures, no normal maps) so each file stays between 26 KB and
  115 KB. A future pass could add baked texture detail at a higher budget.
- The viewer renders one product at a time; there is no side-by-side comparison.

## Expanding the catalogue

1. Group the remaining products by packaging shape (sachet, bottle, tub, carton, box, sack, can,
   produce) and model one reference per shape first.
2. Add them to the `MODELS` table a few at a time; `npm run models` and `npm test` guard the mapping.
3. Re-check the shelf choice, since it shows one product per category.
4. Keep the manifest in step with the catalogue: a renamed or removed product fails the tests rather
   than showing the wrong model.

# 3D products

Every product in the catalogue can be turned in the customer's hand. The model sits on the product
card itself, and the same model opens larger on the product page. Models are binary glTF (`.glb`),
rendered with Three.js, and they are an enhancement over the product photograph, never a replacement
for it: if 3D is unavailable, the photograph is already there.

## What is modelled

All 28 catalogue products, across all seven categories. Each entry is the product's own packaging
type, in its own colours.

| Product | Id | Category | Model | Shape |
| --- | --- | --- | --- | --- |
| Local Rice | `p1` | Foodstuff | `rice-sack.glb` | woven sack, folded and stitched top |
| Semovita | `p2` | Foodstuff | `semovita-bag.glb` | printed flour bag with a sealed seam |
| Garri (Ijebu) | `p3` | Foodstuff | `garri-bag.glb` | tied poly bag, garri showing through |
| Beans (Oloyin) | `p4` | Foodstuff | `beans-sack.glb` | sack with a window of beans |
| Palm Oil | `p5` | Foodstuff | `palm-oil-bottle.glb` | jerry bottle with a moulded handle |
| Groundnut Oil | `p6` | Foodstuff | `groundnut-oil-bottle.glb` | tall clear bottle, golden oil |
| Indomie Noodles | `p7` | Snacks | `noodle-pack.glb` | flat pillow pack, crimped ends |
| Plantain Chips | `p8` | Snacks | `plantain-chips.glb` | standing snack bag with chips inside |
| Chin Chin | `p9` | Snacks | `chin-chin-tub.glb` | squat tub with a lid |
| Meat Pie | `p10` | Snacks | `meat-pie.glb` | domed pastry with a crimped edge |
| Peak Milk | `p11` | Drinks & Dairy | `milk-sachet.glb` | crimped sachet |
| Bottled Water | `p12` | Drinks & Dairy | `water-bottle.glb` | PET bottle, ribbed ring, screw cap |
| Coca-Cola | `p13` | Drinks & Dairy | `cola-bottle.glb` | plain glass bottle of cola |
| Fresh Yoghurt | `p14` | Drinks & Dairy | `yoghurt-tub.glb` | tapered tub with a foil lid |
| Fresh Tomatoes | `p15` | Fresh Produce | `tomatoes.glb` | three tomatoes with calyxes |
| Onions | `p16` | Fresh Produce | `onions.glb` | three onions with papery necks |
| Yam Tubers | `p17` | Fresh Produce | `yam-tubers.glb` | three tubers with rough skin |
| Fresh Pepper Mix | `p18` | Fresh Produce | `pepper-mix.glb` | red and green pods with stems |
| Dish Soap | `p19` | Household | `dish-soap.glb` | bottle with a pump head |
| Toilet Rolls | `p20` | Household | `toilet-roll.glb` | roll with a cardboard core |
| Detergent Powder | `p21` | Household | `detergent-sachet.glb` | crimped sachet with a colour block |
| Insecticide Spray | `p22` | Household | `insect-spray.glb` | aerosol can with a spray head |
| Bread | `p23` | Bakery | `bread-loaf.glb` | scored, domed loaf |
| Climax Energy Drink | `p24` | Drinks & Dairy | `energy-can.glb` | slim aluminium can |
| Pepsi | `p25` | Drinks & Dairy | `cola-pet-bottle.glb` | PET bottle of cola |
| Malt | `p26` | Drinks & Dairy | `malt-bottle.glb` | brown glass bottle, crown cap |
| Dudu (Milky Drink) | `p27` | Drinks & Dairy | `milk-carton.glb` | carton with a gabled top |
| Perfumes | `p28` | Beauty & Personal Care | `body-spray.glb` | aerosol can with a cap |

## Where the models come from

Every model is **original geometry authored for this project**, in
`apps/web/scripts/build-product-models.mjs`, and exported to `.glb` by that script. The assets are
therefore owned by the project (CC0-1.0 as far as this repository is concerned) and carry no
third-party licence obligations. No external model was downloaded, so there is no third-party
attribution to make.

## Branded products

The store cannot reproduce a manufacturer's pack without that manufacturer's artwork and permission,
so no model here copies a brand's trade dress. Six products are sold under someone else's name, and
for those the model is a **generic pack of the right type** and the manifest marks it `neutral`:

`p7` Indomie Noodles, `p11` Peak Milk, `p13` Coca-Cola, `p24` Climax Energy Drink, `p25` Pepsi,
`p27` Dudu (Milky Drink).

For those six the larger viewer says so in as many words ("Generic model of the pack · the photograph
shows the actual product"), and the card keeps the genuine catalogue photograph underneath the model.
No logo, brand name, printed text or invented variant appears on any model. The product's real name,
price, stock and description always come from the database and are rendered by the page around it.

If a product has no approved model, the storefront shows its photograph. A model is never shown for a
product it was not built for: the manifest stores the product name and category next to the id, and
`apps/web/tests/product3d.test.mjs` fails if either stops matching `apps/api/app/products.py`.

## The manifest

`apps/web/static/models/catalogue.json` is the only mapping between products and models. It is a
static file, served with the other static assets, revalidated on each page load, and about 11 KB.

```json
{
  "product": "p13",
  "productName": "Coca-Cola",
  "category": "Drinks & Dairy",
  "src": "/static/models/cola-bottle.glb",
  "bytes": 27084,
  "accent": "#f7ece8",
  "spin": 0.2,
  "neutral": true,
  "licence": "Original geometry authored for this project (CC0-1.0). No third-party assets, no brand artwork.",
  "source": "apps/web/scripts/build-product-models.mjs"
}
```

Adding a model never requires touching the viewer:

1. Add a builder to `scripts/build-product-models.mjs` and an entry to its `MODELS` table, using the
   product's catalogue id and exact name.
2. Run `npm run models`. The script writes the `.glb` files and regenerates `catalogue.json`.
3. Run `npm test`; the tests check the id, name and category against the API catalogue, the glTF
   header of every file, and that the manifest covers the catalogue exactly.

## The catalogue cards

The model is drawn on the card, in the space the photograph occupies. Twenty-eight cards do not mean
twenty-eight WebGL contexts:

- **One renderer for the whole grid.** A single fixed canvas sits over the page and each card is drawn
  into its own viewport and scissor rectangle, computed from the card's own box
  (`cardFrame()` in `src/product3d-policy.ts`). The overlay takes no pointer events at all.
- **A budget per device.** `cardBudget()` gives a desktop up to twelve cards with a live model, a
  phone or tablet six, and a device with 2 GB of memory, Save-Data, a 2G connection or no WebGL none
  at all. The slots go to the cards the customer is looking at: two IntersectionObservers report which
  cards are near the viewport and how much of each one is visible, `rankCards()` orders them by that
  share, and `planCards()` decides the evictions before the fills. Deciding the fills first leaves the
  freed slot empty until some other event happens to come along, which is how a customer scrolling to
  the end of the catalogue ends up looking at photographs; a card that scrolled away always gives its
  slot back, and the card under a finger is never torn down.
- **Frames on demand.** There is no animation loop on the catalogue. A frame is drawn when a model
  arrives, when a card is turned, on scroll, and on resize; an idle catalogue draws nothing.
- **The drag is the card's, not the canvas's.** A pointer down on a card is followed on the window, so
  a finger that slips off a 185px card keeps turning it. A turn is only counted once the pointer has
  moved 6px, so a tap still opens the product; the click that follows a real turn is swallowed in the
  capture phase, and the browser's own image drag is disabled, because that would swallow the pointer
  moves half way through a turn.
- **The photograph steps aside, not away.** While a card shows a model its picture is hidden, and if
  the model ever fails to load the class comes off and the picture is back.
- **Touch.** A card sets `touch-action: pan-y`, so a sideways drag turns the model while a vertical
  drag still scrolls the page. Two fingers pinch to zoom the card's model.

The larger viewer on the product page is unchanged and still opens from the `3D` badge and from
"View in 3D".

## The viewer

- **Engine**: Three.js (bundled locally, no CDN) in `apps/web/src/product3d.ts`, built to
  `static/js/product3d.js` by `npm run build`, 625 KB minified. It is requested only when 3D is
  actually used, never during the first paint.
- **Loader**: `static/js/product3d-loader.js`, about 12 KB of plain JavaScript. It reads the manifest,
  marks the products that have a model, and pulls the engine in when the catalogue grid or the
  homepage shelf comes near the viewport.
- **Controls**: drag turns, two fingers or the wheel zoom, the arrow keys turn and tilt, `+` and `-`
  zoom, `R` resets, Escape closes. Add to cart from the viewer presses the card's own control, so the
  cart, checkout and payment code are untouched.

## Performance

Measured in headless Chrome on this machine, on the commit that added the cards, with the local API
and its test data:

- 54,766 B of JavaScript before the load event at about 280 ms; the 3D engine is requested after the
  page is usable, not before.
- A catalogue page holds **two** WebGL contexts at most: the card overlay and the homepage shelf. The
  viewer opens a third only while it is on screen, and releases it when it closes.
- Twelve cards hold a live model on a 1440 × 1000 desktop and six on a 390, 430 or 768px viewport; the
  rest keep their photographs and take a slot as they scroll in. A sweep of the whole catalogue in
  headless Chrome at 1440px put a model on all 28 cards at some point and kept 12 live at every scroll
  position, with two WebGL contexts in the page throughout.
- An idle catalogue schedules no frames. Closing the viewer stops its loop (0 draw calls measured
  after close).
- Models are cached in an LRU of six parsed scenes and cloned per surface, so geometry and materials
  are shared. A disposed surface releases its renderer and its WebGL context, and each viewer visit
  gets a fresh canvas, because a lost context cannot be revived on the same element.
- Reduced motion: no idle turn anywhere, and the model is still draggable. A still frame is drawn for
  the shelf.
- No WebGL, Save-Data or a 2G connection: the loader does nothing and every card keeps its photograph.

## Known limitations

- Models are stylised, unbranded representations of the packaging type, not reproductions of a
  specific manufacturer's pack. For the six branded products the storefront says so.
- Geometry is deliberately simple (no textures, no normal maps) so each file stays between 11 KB and
  107 KB. A later pass could add baked texture detail at a higher budget.
- The card models are turned by a drag and pinched with two fingers; a physical Android device has not
  been tested in this environment. The touch behaviour was exercised through Chrome's touch emulation
  at a 390 × 844 phone viewport (see the pull request).
- The viewer renders one product at a time; there is no side-by-side comparison.

## Expanding or changing the catalogue

1. Group any new product by packaging shape (sachet, bottle, tub, carton, box, sack, can, produce) and
   reuse the closest builder before writing a new one.
2. Add the entry to the `MODELS` table; `npm run models` and `npm test` guard the mapping.
3. If the product is sold under someone else's brand, mark the entry `neutral` so the viewer says the
   model is generic.
4. Keep the manifest in step with the catalogue: a renamed or removed product fails the tests rather
   than showing the wrong model.

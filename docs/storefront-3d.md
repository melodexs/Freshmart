# The 3D hero

The homepage stages seven pieces of produce in 3D above the fold. This note explains what runs,
what it costs, and what happens when it cannot run.

## Files

| File | Job |
| --- | --- |
| `apps/web/src/hero3d.ts` | Builds the scene with Three.js. Procedural geometry and materials, no models or textures to download. |
| `apps/web/src/frame-loop.ts` | The hero's only animation-frame scheduler, plus the 900 ms entrance. No DOM, no Three.js, so it is unit tested directly. |
| `apps/web/static/js/hero3d.js` | Built output. Lazy-loaded, homepage only. |
| `apps/web/static/js/hero-loader.js` | Decides whether to load the scene at all, then loads it once. Plain JS so it can be unit tested. |
| `apps/web/static/storefront3d.css` | The hero stage, the product-card and category polish, the reduced-motion rules. |
| `apps/web/tests/hero-loader.test.mjs` | Pins the loader decision. |
| `apps/web/tests/hero-lifecycle.test.mjs` | Drives the scheduler with a fake clock: one chain, pause, resume, dispose, frame budget. |

## What decides whether the scene runs

`freshmartHero3dLoader.decide()` returns one of three answers:

| Condition | Result |
| --- | --- |
| No WebGL context | `off` — the photo hero stays |
| `navigator.connection.saveData` | `off` — the photo hero stays |
| `prefers-reduced-motion: reduce` | `static` — one frame is drawn, nothing moves |
| Otherwise | `animate` |

Quality is `low` on narrow screens or low-core, low-memory devices: fewer segments, no shadow
maps, a lower pixel-ratio cap, and two fewer items. The scene renders at most 1.6 device pixels
per CSS pixel (1.15 on the low tier), pauses when the hero leaves the viewport or the tab is hidden,
and stops entirely if the WebGL context is lost.

## One frame scheduler

The entrance and the float are two things that want to draw, but they are one animation. Both are
driven by `createFrameLoop` in `apps/web/src/frame-loop.ts`:

- **One chain.** The loop holds at most one pending `requestAnimationFrame`. A start while it is
  already running is ignored, so repeated starts, a resume from the visibility handler and a resume
  from the intersection observer cannot stack up a second chain.
- **One paint per frame.** `onFrame` advances the entrance (until it is done), the pointer easing
  and the produce motion, then calls `paint()` once. The entrance no longer schedules its own frames
  and cannot paint twice in the same frame.
- **The entrance follows the loop.** `createIntro(900)` advances only when the loop hands it a
  delta, so leaving the hero mid-entrance freezes it where it is, and coming back continues from
  there instead of restarting or snapping to the end. The 900 ms ease-out is unchanged.
- **Parking.** Leaving the viewport (`IntersectionObserver`) or hiding the tab (`visibilitychange`)
  calls `stop()`, which cancels the pending frame. Coming back calls `run()`, which starts the same
  chain again.
- **Reduced motion** never starts the loop at all: `run()` paints one frame through `paintOnce()`
  and returns.
- **Teardown** calls `loop.dispose()`, which cancels the pending frame and refuses later starts, and
  the whole teardown is guarded so a second call (or a lost context after a dispose) does nothing.

## Why the photo cards are still in the markup

They are the fallback. The stylesheet retires them only while the stage carries `.hero3d-on`, which
is added after the renderer has been created and the first frame has been painted. If the bundle
404s, the context cannot be created, or the visitor has save-data, nothing hides them.

## Rebuilding

    cd apps/web
    npm run build

That runs `tsc --noEmit`, rebuilds `static/js/main.js`, then bundles `src/hero3d.ts` into
`static/js/hero3d.js` with `--global-name=freshmartHero3d`. Commit both bundles: CI fails if
`static/js` is out of date.

## Security

The Content Security Policy is unchanged: the scene is a same-origin script and needs nothing else.
There is no CDN, no inline script and no network call from the scene.

## Cost

`static/js/hero3d.js` is about 573 kB minified, 148 kB gzipped, and is requested only on the
homepage and only when the loader decides the device can afford it. It never blocks the product
grid, the cart or checkout, which are all server-rendered or in `main.js`.

## Cost control

The hero is decoration, so it is the last thing to run and the first thing to stop.

| Rule | What it does |
| --- | --- |
| After `load` | The loader waits for the page `load` event, then a ~350 ms idle window, then the hero's on-screen check. Nothing heavy is fetched while the shop is still coming up. |
| Low priority | The injected `hero3d.js` script carries `fetchPriority="low"`, so product images and the grid are scheduled first. |
| Skip when it cannot work | No WebGL, save-data, or `deviceMemory <= 2` all decide `"off"`: the photo cards stay, and `hero3d.js` is never requested. |
| Reduced motion | Decides `"static"`: one frame, no loop. |
| Frame budget | 60 fps on the high tier, 40 fps on the low tier; the loop also parks when the hero leaves the viewport (`IntersectionObserver`) or the tab is hidden (`visibilitychange`). |
| Cheap geometry | 32 segments (18 low), a 64-segment shadow ring, and a drawing buffer capped at 1.6x (1.15x low). |
| Clean exit | `teardown()` frees geometries, materials and the environment texture, disconnects both observers, removes both listeners, and drops the GL context. |

The scene bundle is 573 KB minified and about 148 KB gzipped. Production already serves static
files with Brotli, so the transfer is nearer 120 KB, and it is off the critical path entirely.

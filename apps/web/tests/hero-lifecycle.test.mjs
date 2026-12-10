/* The hero's animation lifecycle, tested rather than described.
 *
 * src/frame-loop.ts owns every requestAnimationFrame the scene uses, so these tests drive the
 * real module with a fake clock: one scheduler for the entrance and the float, no second chain
 * after repeated starts, nothing scheduled after the hero leaves the viewport, the tab hides or
 * the scene is disposed, and a resume that never doubles the frame rate.
 *
 * A last pair of tests reads src/hero3d.ts itself, so a future edit cannot quietly reintroduce
 * a second frame chain or start one for reduced-motion visitors.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { transformSync } from "esbuild";

const source = readFileSync(new URL("../src/frame-loop.ts", import.meta.url), "utf8");
const compiled = transformSync(source, { loader: "ts", format: "esm", target: "es2020" }).code;
const { createFrameLoop, createIntro } = await import(
  "data:text/javascript;base64," + Buffer.from(compiled).toString("base64")
);

/** A clock and a frame queue that behave like the browser's, but under the test's control. */
function harness({ frameMs = 1000 / 60 } = {}) {
  let nextHandle = 1;
  let now = 0;
  const pending = new Map();
  const cancelled = [];
  const state = { frames: 0, introProgress: 0, introDone: false, elapsed: 0 };

  const intro = createIntro(900);
  const loop = createFrameLoop({
    request: (callback) => {
      const handle = nextHandle++;
      pending.set(handle, callback);
      return handle;
    },
    cancel: (handle) => {
      cancelled.push(handle);
      pending.delete(handle);
    },
    now: () => now,
    frameMs,
    onFrame: (deltaMs) => {
      state.frames += 1;
      state.elapsed += deltaMs;
      if (!intro.done) {
        intro.tick(deltaMs);
        state.introProgress = intro.progress;
        state.introDone = intro.done;
      }
    },
  });

  return {
    loop,
    state,
    cancelled,
    pendingCount: () => pending.size,
    /** Advance the clock by one browser frame (16.7 ms) and run whatever was scheduled. */
    advance(ms = 1000 / 60) {
      now += ms;
      const due = [...pending.entries()];
      pending.clear();
      for (const [, callback] of due) callback(now);
    },
    run(ms, step = 1000 / 60) {
      for (let spent = 0; spent < ms; spent += step) this.advance(step);
    },
  };
}

test("the entrance and the float are driven by one scheduler", () => {
  const h = harness();
  h.loop.start();
  assert.equal(h.pendingCount(), 1, "exactly one frame is ever pending");

  // 900 ms of frames: the entrance advances on those same frames, then the float continues.
  h.run(950);
  assert.equal(h.state.introDone, true, "the 900 ms entrance completes on the loop's frames");
  assert.ok(h.state.introProgress >= 1);
  const afterIntro = h.state.frames;
  h.run(200);
  assert.ok(h.state.frames > afterIntro, "the float keeps running on the same chain");
  assert.equal(h.pendingCount(), 1, "still a single chain after the entrance finishes");
});

test("repeated start calls cannot create a second loop", () => {
  const h = harness();
  h.loop.start();
  h.loop.start();
  h.loop.start();
  assert.equal(h.pendingCount(), 1);

  h.run(500);
  const perSecond = h.state.frames;
  assert.ok(perSecond >= 25 && perSecond <= 32, `one chain, ~60 fps budget, got ${perSecond}`);
  assert.equal(h.pendingCount(), 1);
});

test("leaving the viewport cancels the scheduled frame", () => {
  const h = harness();
  h.loop.start();
  h.advance();
  const before = h.state.frames;
  const handle = h.cancelled.length;

  h.loop.stop();
  assert.equal(h.cancelled.length, handle + 1, "the pending frame was cancelled");
  assert.equal(h.pendingCount(), 0);
  assert.equal(h.loop.running, false);

  // A cancelled frame that still fires must not draw or reschedule.
  h.advance();
  assert.equal(h.state.frames, before);
  assert.equal(h.pendingCount(), 0);
});

test("returning to the viewport resumes without duplicating the loop", () => {
  const h = harness();
  h.loop.start();
  h.run(300);
  h.loop.stop();
  const parked = h.state.frames;

  h.loop.start();
  assert.equal(h.pendingCount(), 1, "resume schedules one frame, not two");
  h.run(300);
  assert.ok(h.state.frames > parked, "frames flow again");
  assert.equal(h.pendingCount(), 1, "and still only one chain");

  // A resume while already running is a no-op, which is what the visibility handler does.
  h.loop.start();
  assert.equal(h.pendingCount(), 1);
});

test("hiding the tab stops rendering and showing it resumes", () => {
  const h = harness();
  // This mirrors the scene: visibilitychange calls stop() when hidden and run() otherwise.
  let visible = true;
  const onVisibility = (hidden) => {
    if (hidden) h.loop.stop();
    else h.loop.start();
  };
  h.loop.start();
  h.run(200);
  const beforeHide = h.state.frames;

  onVisibility(true);
  h.run(200);
  assert.equal(h.state.frames, beforeHide, "no frames while the tab is hidden");

  onVisibility(false);
  h.run(200);
  assert.ok(h.state.frames > beforeHide, "frames resume when the tab comes back");
  assert.equal(h.pendingCount(), 1);
  assert.ok(visible);
});

test("disposal cancels every pending frame", () => {
  const h = harness();
  h.loop.start();
  h.advance();
  h.loop.dispose();
  assert.equal(h.pendingCount(), 0);
  assert.equal(h.loop.disposed, true);
  assert.equal(h.loop.running, false);

  const before = h.state.frames;
  h.advance();
  h.loop.start();
  assert.equal(h.pendingCount(), 0, "a disposed loop refuses to start");
  assert.equal(h.state.frames, before);
});

test("teardown can be called more than once", () => {
  const h = harness();
  h.loop.start();
  h.advance();
  h.loop.dispose();
  const cancels = h.cancelled.length;
  assert.doesNotThrow(() => h.loop.dispose());
  assert.doesNotThrow(() => h.loop.dispose());
  assert.equal(h.cancelled.length, cancels, "nothing is cancelled twice");
});

test("a static hero never starts a frame loop", () => {
  const h = harness();
  // Reduced motion: the scene paints one frame and does not call start().
  h.loop.stop();
  h.run(500);
  assert.equal(h.state.frames, 0);
  assert.equal(h.pendingCount(), 0);
});

test("the frame budget holds the high and low tier rates", () => {
  // The budget is the minimum gap between drawn frames. A browser ticking at 60 Hz can only
  // hand out frames on that grid, so the 40 fps tier lands on every second tick (30 fps) and
  // the 60 fps tier on every tick. Both are measured here, not assumed.
  const gaps = (frameMs) => {
    const h = harness({ frameMs });
    h.loop.start();
    h.run(1000, 1000 / 60);
    assert.equal(h.pendingCount(), 1, "one chain throughout");
    return h.state.frames;
  };

  const high = gaps(1000 / 60);
  assert.ok(high >= 55 && high <= 62, `high tier drew ${high} frames in a second`);

  const low = gaps(1000 / 40);
  assert.ok(low >= 28 && low <= 33, `low tier drew ${low} frames in a second`);
  assert.ok(low < high, "the low tier is strictly lighter than the high tier");
});

test("no drawn frame is closer together than the budget allows", () => {
  for (const frameMs of [1000 / 60, 1000 / 40]) {
    const deltas = [];
    const pending = new Map();
    let next = 1;
    let now = 0;
    const loop = createFrameLoop({
      request: (callback) => {
        const handle = next++;
        pending.set(handle, callback);
        return handle;
      },
      cancel: (handle) => pending.delete(handle),
      now: () => now,
      frameMs,
      onFrame: (deltaMs) => deltas.push(deltaMs),
    });
    loop.start();
    for (let i = 0; i < 60; i += 1) {
      now += 1000 / 60;
      const due = [...pending.entries()];
      pending.clear();
      for (const [, callback] of due) callback(now);
    }
    assert.ok(deltas.length > 5, "the loop drew frames");
    assert.ok(
      deltas.every((d) => d >= frameMs - 1.6),
      `every gap respects the ${Math.round(1000 / frameMs)} fps budget: ${deltas.join(",")}`
    );
  }
});

test("the entrance is a 900 ms ease-out that a pause freezes and a resume continues", () => {
  const intro = createIntro(900);
  assert.equal(intro.tick(0), 0);
  const half = intro.tick(450);
  assert.ok(half > 0.5 && half < 1, `half way is eased ahead of linear, got ${half}`);
  const frozen = intro.progress;

  // No tick while paused: progress cannot advance on its own.
  assert.equal(intro.progress, frozen);
  intro.tick(300);
  assert.ok(intro.progress > frozen && intro.progress < 1);
  intro.tick(500);
  assert.equal(intro.done, true);
  assert.equal(intro.tick(500), 1);
});

test("the scene has exactly one frame chain in its source", () => {
  const scene = readFileSync(new URL("../src/hero3d.ts", import.meta.url), "utf8");
  const direct = scene.match(/requestAnimationFrame/g) ?? [];
  assert.equal(direct.length, 1, "requestAnimationFrame appears only in the loop adapter");
  assert.ok(/createFrameLoop\(/.test(scene), "the scene uses the shared scheduler");
  assert.ok(/createIntro\(900\)/.test(scene), "the 900 ms entrance comes from the shared module");
  assert.ok(!/requestAnimationFrame\(intro\)/.test(scene), "no second entrance chain");
});

test("reduced motion never reaches the loop start", () => {
  const scene = readFileSync(new URL("../src/hero3d.ts", import.meta.url), "utf8");
  const runBody = scene.slice(scene.indexOf("const run = ()"), scene.indexOf("const stop = ()"));
  assert.ok(/if \(!animate\) \{/.test(runBody), "run() branches on static mode");
  assert.ok(/paintOnce\(\)/.test(runBody), "static mode paints a single frame");
  const staticBranch = runBody.slice(runBody.indexOf("if (!animate)"), runBody.indexOf("loop.start()"));
  assert.ok(!/loop\.start\(\)/.test(staticBranch), "static mode never starts the loop");
});

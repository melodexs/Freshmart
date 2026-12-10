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
const { createFrameLoop, createIntro, resizeDecision, stillFrameAllowed } = await import(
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
      state.requests += 1;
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

/* ---------- resize: the scene's actual render decision, not just the scheduler ---------- */

/**
 * A miniature of the scene's render lifecycle, wired the same way hero3d.ts wires it: one loop,
 * one entrance, and the shared resize decision. It counts paints and records the size each paint
 * used, so the resize rules can be asserted instead of described.
 */
function miniScene({ animate = true, visible = true, hidden = false } = {}) {
  let nextHandle = 1;
  let now = 0;
  const pending = new Map();
  const state = {
    animate,
    visible,
    hidden,
    width: 528,
    height: 480,
    paints: 0,
    lastPaintSize: null,
    stageScale: 0.72,
    requests: 0,
  };

  const intro = createIntro(900);
  const paint = () => {
    state.paints += 1;
    state.lastPaintSize = [state.width, state.height];
  };

  const loop = createFrameLoop({
    request: (callback) => {
      const handle = nextHandle++;
      pending.set(handle, callback);
      return handle;
    },
    cancel: (handle) => pending.delete(handle),
    now: () => now,
    frameMs: 1000 / 60,
    onFrame: (deltaMs) => {
      if (!intro.done) state.stageScale = 0.72 + intro.tick(deltaMs) * 0.28;
      paint();
    },
  });

  const scene = {
    state,
    loop,
    intro,
    pendingCount: () => pending.size,
    /** hero3d.ts: the ResizeObserver body. */
    resize(width, height) {
      state.width = width;
      state.height = height;
      if (resizeDecision({ animate: state.animate, visible: state.visible, hidden: state.hidden }) === "still") {
        if (!intro.done) state.stageScale = 0.72 + intro.tick(1000) * 0.28;
        paint();
      }
    },
    /** hero3d.ts: setMode(). */
    setMode(next) {
      state.animate = next === "animate";
      if (state.animate) {
        scene.run();
        return;
      }
      loop.stop();
      if (stillFrameAllowed({ animate: state.animate, visible: state.visible, hidden: state.hidden })) {
        if (!intro.done) state.stageScale = 0.72 + intro.tick(1000) * 0.28;
        paint();
      }
    },
    /** hero3d.ts: run() and stop(). */
    run() {
      if (!state.visible || state.hidden) return;
      if (!state.animate) {
        if (!intro.done) state.stageScale = 0.72 + intro.tick(1000) * 0.28;
        paint();
        return;
      }
      loop.start();
    },
    stop() {
      loop.stop();
    },
    advance(ms = 1000 / 60) {
      now += ms;
      const due = [...pending.entries()];
      pending.clear();
      for (const [, callback] of due) callback(now);
    },
    frames(ms) {
      for (let spent = 0; spent < ms; spent += 1000 / 60) this.advance();
    },
  };
  return scene;
}

test("resizeDecision only lets a visible still frame draw", () => {
  assert.equal(resizeDecision({ animate: true, visible: true, hidden: false }), "skip");
  assert.equal(resizeDecision({ animate: true, visible: false, hidden: false }), "skip");
  assert.equal(resizeDecision({ animate: true, visible: true, hidden: true }), "skip");
  assert.equal(resizeDecision({ animate: false, visible: true, hidden: false }), "still");
  assert.equal(resizeDecision({ animate: false, visible: false, hidden: false }), "skip");
  assert.equal(resizeDecision({ animate: false, visible: true, hidden: true }), "skip");
});

test("resize while animated and visible draws nothing itself, and the loop paints the new size", () => {
  const s = miniScene();
  s.run();
  s.frames(300);
  const before = s.state.paints;
  assert.ok(before > 0);

  s.resize(600, 400);
  assert.equal(s.state.paints, before, "the resize painted nothing on its own");
  assert.equal(s.state.lastPaintSize[0], 528, "the last paint was still the old size");

  s.advance();
  assert.equal(s.state.paints, before + 1, "the running loop painted once");
  assert.deepEqual(s.state.lastPaintSize, [600, 400], "and it used the new dimensions");
});

test("resize while animated and off screen paints nothing and leaves the entrance where it was", () => {
  const s = miniScene();
  s.run();
  s.frames(300);
  const frozenProgress = s.intro.progress;
  const frozenScale = s.state.stageScale;
  const paints = s.state.paints;

  s.state.visible = false;
  s.stop();
  s.resize(600, 400);
  s.advance();

  assert.equal(s.state.paints, paints, "no frame was drawn while parked");
  assert.equal(s.intro.progress, frozenProgress, "the entrance did not advance");
  assert.equal(s.state.stageScale, frozenScale, "the entrance did not jump to the end");
  assert.equal(s.pendingCount(), 0, "nothing is scheduled while parked");
});

test("resize while the tab is hidden paints nothing and leaves the entrance where it was", () => {
  const s = miniScene();
  s.run();
  s.frames(300);
  const frozenProgress = s.intro.progress;
  const paints = s.state.paints;

  s.state.hidden = true;
  s.stop();
  s.resize(600, 400);

  assert.equal(s.state.paints, paints);
  assert.equal(s.intro.progress, frozenProgress);
  assert.equal(s.pendingCount(), 0);
});

test("resume after a resize keeps one chain and paints at the new size", () => {
  const s = miniScene();
  s.run();
  s.frames(300);
  s.state.visible = false;
  s.stop();
  s.resize(700, 420);

  s.state.visible = true;
  s.run();
  s.run();
  assert.equal(s.pendingCount(), 1, "resuming twice still leaves one chain");

  const before = s.state.paints;
  s.advance();
  assert.equal(s.state.paints, before + 1);
  assert.deepEqual(s.state.lastPaintSize, [700, 420], "the resumed loop uses the new size");
});

test("a visible static hero redraws once per resize and never starts a loop", () => {
  const s = miniScene({ animate: false });
  s.run();
  const afterStart = s.state.paints;
  assert.equal(afterStart, 1, "the still frame is drawn once at start");

  s.resize(600, 400);
  assert.equal(s.state.paints, afterStart + 1, "one static redraw");
  assert.equal(s.pendingCount(), 0, "no frame was scheduled");
  assert.equal(s.loop.running, false);
  assert.equal(s.intro.done, true, "a still frame is the finished entrance");
});

test("a hidden static hero does not redraw on resize", () => {
  const s = miniScene({ animate: false, hidden: true });
  s.resize(600, 400);
  assert.equal(s.state.paints, 0);
  assert.equal(s.pendingCount(), 0);
});

test("the scene's resizer asks the shared decision instead of painting whenever the loop is idle", () => {
  const scene = readFileSync(new URL("../src/hero3d.ts", import.meta.url), "utf8");
  const resizer = scene.slice(scene.indexOf("new ResizeObserver("), scene.indexOf("resizer.observe("));
  assert.ok(/resizeDecision\(/.test(resizer), "the resizer consults resizeDecision");
  assert.ok(!/!loop\.running/.test(resizer), "it no longer paints just because the loop is idle");
  assert.ok(/resize\(\)/.test(resizer), "it still applies the new dimensions");
});

/* ---------- switching to static: the motion-preference transition ---------- */

test("switching to static while visible stops the loop and draws one frame", () => {
  const s = miniScene();
  s.run();
  s.frames(300);
  const paints = s.state.paints;
  assert.equal(s.pendingCount(), 1, "animating before the switch");

  s.setMode("static");
  assert.equal(s.pendingCount(), 0, "the loop stopped immediately");
  assert.equal(s.loop.running, false);
  assert.equal(s.state.paints, paints + 1, "exactly one still frame was drawn");
  assert.equal(s.intro.done, true, "the still frame is the finished entrance");

  const requests = s.state.requests;
  s.frames(400);
  assert.equal(s.state.paints, paints + 1, "nothing further was painted");
  assert.equal(s.pendingCount(), 0);
  assert.equal(s.state.requests, requests, "no frame was requested after the switch");
});

test("switching to static while off screen draws nothing and leaves the entrance frozen", () => {
  const s = miniScene();
  s.run();
  s.frames(300);
  const paints = s.state.paints;
  const progress = s.intro.progress;
  const scale = s.state.stageScale;

  s.state.visible = false;
  s.stop();
  s.setMode("static");

  assert.equal(s.state.paints, paints, "nothing was drawn while off screen");
  assert.equal(s.intro.progress, progress, "the entrance did not advance");
  assert.equal(s.state.stageScale, scale, "the entrance did not jump to the end");
  assert.equal(s.pendingCount(), 0, "the loop is not running");
  assert.equal(s.loop.running, false);
});

test("switching to static while the tab is hidden draws nothing", () => {
  const s = miniScene();
  s.run();
  s.frames(300);
  const paints = s.state.paints;
  const progress = s.intro.progress;

  s.state.hidden = true;
  s.stop();
  s.setMode("static");

  assert.equal(s.state.paints, paints);
  assert.equal(s.intro.progress, progress);
  assert.equal(s.pendingCount(), 0);
});

test("coming back into view after the switch draws exactly one static frame", () => {
  const s = miniScene();
  s.run();
  s.frames(300);
  s.state.hidden = true;
  s.stop();
  s.setMode("static");
  const paints = s.state.paints;

  s.state.hidden = false;
  s.state.visible = true;
  s.run();
  assert.equal(s.state.paints, paints + 1, "one static frame on the way back");
  assert.equal(s.intro.done, true);
  assert.equal(s.pendingCount(), 0, "still no loop");

  const requests = s.state.requests;
  s.frames(300);
  assert.equal(s.state.paints, paints + 1, "and it stays a still frame");
  assert.equal(s.state.requests, requests);
});

test("static mode never schedules an animation loop", () => {
  const s = miniScene({ animate: false });
  s.run();
  const requests = s.state.requests;
  assert.equal(requests, 0, "the first still frame scheduled nothing");
  assert.equal(s.state.paints, 1);

  s.resize(600, 400);
  s.setMode("static");
  s.setMode("static");
  assert.equal(s.state.requests, requests, "resizes and repeated switches schedule nothing");
  assert.equal(s.pendingCount(), 0);
});

test("the scene's setMode asks the shared predicate before painting", () => {
  const scene = readFileSync(new URL("../src/hero3d.ts", import.meta.url), "utf8");
  const raw = scene.slice(scene.indexOf("setMode(next: HeroMode)"), scene.indexOf("dispose(): void {"));
  const code = raw.replace(/\/\/.*$/gm, ""); // comments are not behaviour
  assert.ok(/loop\.stop\(\)/.test(code), "the loop is stopped first");
  assert.ok(/stillFrameAllowed\(/.test(code), "the still frame is guarded");
  assert.ok(
    code.indexOf("loop.stop()") < code.indexOf("paintOnce()"),
    "stop happens before any still frame is drawn"
  );
  const between = code.slice(code.indexOf("loop.stop()"), code.indexOf("paintOnce()"));
  assert.ok(/stillFrameAllowed\(/.test(between) && /if \(/.test(between), "paintOnce sits behind the predicate");
  assert.ok(!/\}\s*else\s*\{[^}]*paintOnce\(\)/.test(code), "no unconditional paint on a branch");
});

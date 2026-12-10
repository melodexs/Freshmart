/* One animation-frame scheduler for the hero.
 *
 * The scene has two things that want to draw: the 900 ms entrance and the steady float that
 * follows it. They must not run as two independent requestAnimationFrame chains, or a frame
 * arrives twice, `paint()` runs twice, and stopping one leaves the other alive.
 *
 * So this module owns every frame. `createFrameLoop` schedules exactly one pending frame at a
 * time, holds the frame budget, and can be started, stopped and disposed repeatedly without
 * ever creating a second chain. `createIntro` is the entrance itself: it advances only when the
 * loop hands it time, so pausing the hero pauses the entrance instead of letting it play on.
 *
 * Both are plain TypeScript with no DOM or Three.js import, so the tests can drive them with a
 * fake clock and prove the lifecycle rather than describe it.
 */

export type FrameRequest = (callback: (time: number) => void) => number;
export type FrameCancel = (handle: number) => void;

export interface FrameLoopOptions {
  /** requestAnimationFrame, or a stand-in in tests. */
  request: FrameRequest;
  /** cancelAnimationFrame, or a stand-in in tests. */
  cancel: FrameCancel;
  /** Time source in milliseconds; defaults to performance.now in the browser. */
  now?: () => number;
  /** Smallest gap between drawn frames, in ms. 1000/60 or 1000/40. */
  frameMs?: number;
  /** Called at most once per frame budget, with the elapsed ms since the last drawn frame. */
  onFrame: (deltaMs: number) => void;
}

export interface FrameLoop {
  /** Begin drawing. Calling it again while running changes nothing. */
  start(): void;
  /** Stop drawing and cancel the pending frame. Safe to call when already stopped. */
  stop(): void;
  /** Stop for good: cancels the pending frame and refuses later starts. Safe to repeat. */
  dispose(): void;
  readonly running: boolean;
  readonly disposed: boolean;
  /** Frames drawn so far; lets a test prove two starts do not double the rate. */
  readonly frames: number;
}

export function createFrameLoop(options: FrameLoopOptions): FrameLoop {
  const { request, cancel, onFrame } = options;
  const now = options.now ?? (() => (typeof performance === "undefined" ? Date.now() : performance.now()));
  const frameMs = options.frameMs ?? 1000 / 60;

  let handle = 0;
  let running = false;
  let disposed = false;
  let frames = 0;
  let lastDrawn = 0;

  const tick = (time: number): void => {
    // The frame we were waiting for has arrived; nothing is pending any more.
    handle = 0;
    if (!running || disposed) return;

    const stamp = typeof time === "number" ? time : now();
    const gap = lastDrawn ? stamp - lastDrawn : frameMs;
    if (gap >= frameMs - 1.5) {
      lastDrawn = stamp;
      frames += 1;
      onFrame(Math.min(gap, 50));
    }
    // Ask for the next frame from inside the same chain: one scheduler, never two.
    schedule();
  };

  const schedule = (): void => {
    if (!running || disposed || handle) return;
    handle = request(tick);
  };

  return {
    start(): void {
      if (disposed || running) return;
      running = true;
      lastDrawn = 0;
      schedule();
    },
    stop(): void {
      running = false;
      if (handle) {
        cancel(handle);
        handle = 0;
      }
    },
    dispose(): void {
      if (disposed) return;
      disposed = true;
      running = false;
      if (handle) {
        cancel(handle);
        handle = 0;
      }
    },
    get running(): boolean {
      return running;
    },
    get disposed(): boolean {
      return disposed;
    },
    get frames(): number {
      return frames;
    },
  };
}

export interface Intro {
  /** Advance by the loop's delta and return the eased progress, 0 to 1. */
  tick(deltaMs: number): number;
  readonly progress: number;
  readonly done: boolean;
}

/**
 * The entrance: a 900 ms ease-out from 72% to full size, dropping into place.
 * It only advances when the loop calls tick(), so a pause freezes it where it was and a
 * resume carries on from there rather than restarting or jumping to the end.
 */
export function createIntro(durationMs = 900): Intro {
  let elapsed = 0;
  let progress = 0;

  return {
    tick(deltaMs: number): number {
      if (progress >= 1) return 1;
      elapsed += Math.max(0, deltaMs);
      const t = durationMs <= 0 ? 1 : Math.min(1, elapsed / durationMs);
      progress = t;
      return 1 - (1 - t) ** 3;
    },
    get progress(): number {
      return progress;
    },
    get done(): boolean {
      return progress >= 1;
    },
  };
}

export interface RenderState {
  /** True when the scene animates, false when it is a single still frame (reduced motion). */
  animate: boolean;
  /** The hero's last known on-screen state. */
  visible: boolean;
  /** document.hidden. */
  hidden: boolean;
}

export type ResizeDecision = "skip" | "still";

/**
 * May one still frame be drawn right now?
 *
 * Only when nothing is animating and someone can actually see it. A parked hero (off screen or a
 * hidden tab) must stay dark, and drawing there would also finish the entrance unseen, because the
 * still-frame path completes it in a single step.
 */
export function stillFrameAllowed(state: RenderState): boolean {
  return !state.animate && !state.hidden && state.visible;
}

/**
 * What a resize is allowed to draw.
 *
 * An animated scene never paints from a resize: the loop owns every frame, so a resize while the
 * hero is parked (off screen or a hidden tab) must stay dark, and a running loop picks up the new
 * size on its next frame. A still scene has no loop, so it redraws once, and only while someone can
 * actually see it. Resizing never advances the entrance, because only the loop and the still-frame
 * path tick it.
 */
export function resizeDecision(state: RenderState): ResizeDecision {
  return stillFrameAllowed(state) ? "still" : "skip";
}

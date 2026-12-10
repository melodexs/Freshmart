/* The 3D hero loader decides what a visitor gets. These tests pin that decision and the promise
 * that nothing heavy is requested when 3D is off, so a phone with no WebGL or save-data on keeps
 * the photo hero and never downloads the scene. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../static/js/hero-loader.js", import.meta.url), "utf8");

function makeElement(id) {
  const classes = new Set(id ? [] : []);
  return {
    id,
    attributes: {},
    className: "",
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      contains: (c) => classes.has(c),
    },
    getAttribute(name) {
      return this.attributes[name] ?? null;
    },
    setAttribute(name, value) {
      this.attributes[name] = String(value);
    },
    fetchPriority: "",
    getBoundingClientRect() {
      return { top: 100, bottom: 580, left: 0, right: 528, width: 528, height: 480 };
    },
  };
}

function load({
  webgl = true,
  container = true,
  reduced = false,
  saveData = false,
  memory = 8,
  readyState = "interactive",
} = {}) {
  const listeners = {};
  const timers = [];
  const containerEl = container ? makeElement("hero3d") : null;
  const appended = [];
  const head = {
    appendChild(node) {
      appended.push(node);
      return node;
    },
  };
  const doc = {
    readyState,
    head,
    getElementById: (id) => (id === "hero3d" ? containerEl : null),
    querySelector: () => null,
    createElement: (tag) => {
      if (tag !== "canvas") return makeElement(null);
      return {
        getContext: () => (webgl ? { getExtension: () => null } : null),
      };
    },
    addEventListener: () => undefined,
  };
  const win = {
    document: doc,
    innerWidth: 1280,
    innerHeight: 900,
    navigator: { connection: { saveData }, hardwareConcurrency: 8, deviceMemory: memory },
    matchMedia: (q) => ({ matches: q.includes("reduce") ? reduced : false, addEventListener: () => undefined }),
    requestIdleCallback: (fn) => fn(),
    setTimeout: (fn) => {
      timers.push(fn);
      return timers.length;
    },
    flush() {
      while (timers.length) timers.shift()();
    },
    addEventListener(name, fn) {
      (listeners[name] = listeners[name] || []).push(fn);
    },
    fire(name) {
      for (const fn of listeners[name] || []) fn();
    },
    IntersectionObserver: class {
      observe() {}
      disconnect() {}
    },
  };
  const context = vm.createContext({ window: win, document: doc, Promise, console });
  vm.runInContext(source, context, { filename: "hero-loader.js" });
  return { loader: win.freshmartHero3dLoader, containerEl, appended, win };
}

test("no WebGL keeps the photo hero", () => {
  const { loader } = load();
  assert.equal(loader.decide({ webgl: false, reducedMotion: false, saveData: false, width: 1280 }), "off");
});

test("save-data keeps the photo hero, even with WebGL", () => {
  const { loader } = load();
  assert.equal(loader.decide({ webgl: true, reducedMotion: false, saveData: true, width: 1280 }), "off");
});

test("reduced motion asks for a single still frame, not an animation", () => {
  const { loader } = load();
  assert.equal(loader.decide({ webgl: true, reducedMotion: true, saveData: false, width: 1280 }), "static");
});

test("everything available animates", () => {
  const { loader } = load();
  assert.equal(loader.decide({ webgl: true, reducedMotion: false, saveData: false, width: 390 }), "animate");
});

test("with no hero on the page nothing is loaded at all", () => {
  const { loader, appended } = load({ container: false });
  loader.init();
  assert.equal(appended.length, 0);
});

test("without WebGL the container is marked off and no scene is requested", () => {
  const { loader, containerEl, appended } = load({ webgl: false });
  loader.init();
  assert.equal(containerEl.getAttribute("data-hero3d-state"), "off");
  assert.equal(containerEl.getAttribute("data-ready"), "1");
  assert.equal(appended.length, 0);
});

test("with WebGL the scene bundle is requested once and only once", () => {
  const { loader, containerEl, appended, win } = load();
  loader.init();
  win.flush();
  assert.equal(containerEl.getAttribute("data-hero3d-state"), "animate");
  assert.equal(appended.length, 1);
  assert.match(appended[0].src, /\/static\/js\/hero3d\.js$/);
  assert.equal(appended[0].async, true);
  // A second call (a page fragment re-run) must not add a second copy of the scene.
  loader.init();
  win.flush();
  assert.equal(appended.length, 1);
});

test("a 2GB device keeps the photo hero: no scene for hardware that cannot carry it", () => {
  const { loader } = load({ memory: 2 });
  assert.equal(
    loader.decide({ webgl: true, reducedMotion: false, saveData: false, lowMemory: true, width: 1280 }),
    "off"
  );
});

test("a 2GB device is never asked for the scene bundle", () => {
  const { loader, containerEl, appended } = load({ memory: 2 });
  loader.init();
  assert.equal(containerEl.getAttribute("data-hero3d-state"), "off");
  assert.equal(appended.length, 0);
});

test("the scene waits for the load event, so it cannot compete with the shop", () => {
  const { loader, appended, win } = load({ readyState: "loading" });
  loader.init();
  assert.equal(appended.length, 0, "nothing is fetched while the page is still loading");
  win.fire("load");
  win.flush();
  assert.equal(appended.length, 1, "the scene is requested once the page has loaded");
});

test("the scene is fetched at low priority", () => {
  const { loader, appended, win } = load();
  loader.init();
  win.flush();
  assert.equal(appended.length, 1);
  assert.equal(appended[0].fetchPriority, "low");
});

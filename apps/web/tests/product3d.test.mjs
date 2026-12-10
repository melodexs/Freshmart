/* The 3D product system, tested where it is decidable without a GPU.
 *
 * Two layers are covered: the pure maths and policy in src/product3d-math.ts and
 * src/product3d-policy.ts, and the shipped assets themselves. The manifest is checked against the
 * API's own catalogue, so a model can never be attached to the wrong product or to a product that no
 * longer exists, and every model must be a real binary glTF file with geometry in it.
 */

import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import { test } from "node:test";
import { transformSync } from "esbuild";

const compile = (relative) => {
  const source = readFileSync(new URL(relative, import.meta.url), "utf8");
  return transformSync(source, { loader: "ts", format: "esm", target: "es2020" }).code;
};
const load = async (relative) =>
  import("data:text/javascript;base64," + Buffer.from(compile(relative)).toString("base64"));

const math = await load("../src/product3d-math.ts");
const policy = await load("../src/product3d-policy.ts");

const manifestPath = new URL("../static/models/catalogue.json", import.meta.url);
const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));

/** The API's catalogue, read from its own source, so the two cannot drift. */
function catalogueProducts() {
  const source = readFileSync(new URL("../../api/app/products.py", import.meta.url), "utf8");
  const products = [];
  const idPattern = /"id":\s*"(p\d+)"/g;
  let match = idPattern.exec(source);
  while (match) {
    const slice = source.slice(match.index, match.index + 600);
    const name = /"name":\s*"([^"]+)"/.exec(slice);
    const cat = /"cat":\s*"([^"]+)"/.exec(slice);
    products.push({ id: match[1], name: name ? name[1] : "", cat: cat ? cat[1] : "" });
    match = idPattern.exec(source);
  }
  return products;
}

// ---------- maths ----------

test("a drag turns the product a full circle and never wraps past 180 degrees", () => {
  let yaw = 0;
  let pitch = 0;
  for (let i = 0; i < 400; i += 1) {
    const next = math.applyDrag(yaw, pitch, 10, 0);
    yaw = next.yaw;
    pitch = next.pitch;
    assert.ok(Math.abs(yaw) <= Math.PI + 1e-9, `yaw stayed bounded, got ${yaw}`);
  }
  // A quarter turn of 400px at 0.0095 rad/px is well past one revolution.
  const oneTurn = math.applyDrag(0, 0, (Math.PI * 2) / 0.0095, 0);
  assert.ok(Math.abs(oneTurn.yaw) < 1e-6, "a full revolution returns to the start");
});

test("vertical inspection stops short of the poles", () => {
  assert.equal(math.clampPitch(10), math.MAX_PITCH);
  assert.equal(math.clampPitch(-10), -math.MAX_PITCH);
  assert.ok(Math.abs(math.MAX_PITCH - Math.PI / 3) < 1e-9, "60 degrees, so the model never flips");
  const pulled = math.applyDrag(0, 0, 0, 5000);
  assert.equal(pulled.pitch, math.MAX_PITCH);
});

test("zoom is bounded and a pinch scales it by how much closer the fingers got", () => {
  assert.equal(math.clampZoom(0.0001), math.MIN_ZOOM);
  assert.equal(math.clampZoom(99), math.MAX_ZOOM);
  assert.equal(math.zoomFromPinch(1, 100, 100), 1);
  assert.ok(math.zoomFromPinch(1, 100, 50) > 1, "fingers closer, product closer");
  assert.ok(math.zoomFromPinch(1, 100, 200) < 1, "fingers apart, product further");
  assert.equal(math.zoomFromPinch(1, 0, 10), 1, "a zero start distance is ignored");
  assert.equal(math.zoomFromPinch(math.MAX_ZOOM, 100, 10), math.MAX_ZOOM, "never past the limit");
});

test("scrolling zooms in and out and stays within the limits", () => {
  assert.ok(math.zoomFromWheel(1, -120) > 1, "scroll up zooms in");
  assert.ok(math.zoomFromWheel(1, 120) < 1, "scroll down zooms out");
  assert.equal(math.zoomFromWheel(1, -100000), math.MAX_ZOOM);
  assert.equal(math.zoomFromWheel(1, 100000), math.MIN_ZOOM);
});

test("the camera distance frames the model without clipping it", () => {
  const near = math.fitDistance(0.5, 34);
  const far = math.fitDistance(1, 34);
  assert.ok(far > near, "a bigger model needs more distance");
  const halfFov = (34 * Math.PI) / 360;
  assert.ok(near * Math.sin(halfFov) >= 0.5, "the model fits inside the vertical field of view");
});

test("the idle turn is time-based and cannot jump after a long pause", () => {
  assert.equal(math.idleTurn(0.2, 0), 0);
  assert.ok(Math.abs(math.idleTurn(0.2, 0.05) - 0.01) < 1e-9);
  assert.ok(Math.abs(math.idleTurn(0.2, 30) - 0.02) < 1e-9, "a 30 s pause is clamped to a 100 ms step");
});

// ---------- policy ----------

test("3D is offered only where it will not cost the customer data", () => {
  assert.equal(policy.shouldOffer3D({ webgl: true, saveData: false }), true);
  assert.equal(policy.shouldOffer3D({ webgl: false, saveData: false }), false, "no WebGL");
  assert.equal(policy.shouldOffer3D({ webgl: true, saveData: true }), false, "Save-Data on");
  assert.equal(policy.shouldOffer3D({ webgl: true, saveData: false, slowNetwork: true }), false, "2G");
});

test("the shelf shows one product per category", () => {
  const picked = policy.pickShelfItems(manifest, 6);
  const categories = picked.map((entry) => entry.category);
  assert.equal(new Set(categories).size, categories.length, "no category repeats");
  assert.ok(picked.length >= 5, `at least five categories on the shelf, got ${picked.length}`);
  assert.ok(picked.length <= 6);
});

test("a missing manifest or unknown product yields no model", () => {
  assert.equal(policy.modelFor(null, "p1"), null);
  assert.equal(policy.modelFor(manifest, "nope"), null);
  assert.equal(policy.modelFor(manifest, "p1").product, "p1");
});

test("a model is never offered for a product with a different name", () => {
  const entry = policy.modelFor(manifest, "p1");
  assert.equal(policy.isModelForProduct(entry, "Local Rice"), true);
  assert.equal(policy.isModelForProduct(entry, "Beans (Oloyin)"), false);
  assert.equal(policy.isModelForProduct(entry, "  local   rice "), true, "whitespace and case are ignored");
});

// ---------- the shipped assets ----------

test("every model maps to a real catalogue product with the same name and category", () => {
  const products = catalogueProducts();
  assert.ok(products.length >= 28, `read the catalogue, got ${products.length} products`);
  for (const entry of manifest.models) {
    const product = products.find((p) => p.id === entry.product);
    assert.ok(product, `${entry.product} exists in the catalogue`);
    assert.equal(entry.productName, product.name, `${entry.product} name matches the catalogue`);
    assert.equal(entry.category, product.cat, `${entry.product} category matches the catalogue`);
  }
});

test("every product appears at most once and every model declares its licence", () => {
  const ids = manifest.models.map((entry) => entry.product);
  assert.equal(new Set(ids).size, ids.length, "no duplicate product mappings");
  for (const entry of manifest.models) {
    assert.ok(entry.licence && entry.licence.length > 10, `${entry.product} declares a licence`);
    assert.ok(/^\/static\/models\/[a-z0-9-]+\.glb$/.test(entry.src), `${entry.src} is a local glb path`);
    assert.ok(!/^https?:/.test(entry.src), "no external asset host");
  }
});

test("the pilot covers different product shapes across categories", () => {
  const categories = new Set(manifest.models.map((entry) => entry.category));
  assert.ok(categories.size >= 5, `pilot spans at least five categories, got ${categories.size}`);
  assert.ok(manifest.models.length >= 10, `at least ten models in the pilot, got ${manifest.models.length}`);
  const shapes = new Set(manifest.models.map((entry) => entry.src.replace("/static/models/", "").replace(".glb", "")));
  assert.ok(shapes.size >= 10, "ten distinct models, not copies");
});

test("every glb is a real binary glTF with geometry inside", () => {
  for (const entry of manifest.models) {
    const path = new URL(`..${entry.src}`, import.meta.url);
    const bytes = readFileSync(path);
    assert.equal(bytes.toString("utf8", 0, 4), "glTF", `${entry.src} has the glTF magic`);
    assert.equal(bytes.readUInt32LE(4), 2, `${entry.src} is glTF version 2`);
    assert.equal(bytes.readUInt32LE(8), bytes.length, `${entry.src} declares its full length`);
    const jsonLength = bytes.readUInt32LE(12);
    const json = JSON.parse(bytes.toString("utf8", 20, 20 + jsonLength));
    assert.equal(json.asset.version, "2.0");
    assert.ok(Array.isArray(json.meshes) && json.meshes.length >= 1, `${entry.src} contains meshes`);
    assert.ok(Array.isArray(json.buffers) && json.buffers[0].byteLength > 0, `${entry.src} has buffer data`);
    assert.ok(statSync(path).size === bytes.length);
    assert.ok(bytes.length < 200_000, `${entry.src} stays under 200 KB, got ${bytes.length}`);
  }
});

test("the manifest is small enough to fetch on every page", () => {
  const bytes = statSync(manifestPath).size;
  assert.ok(bytes < 12_000, `manifest is ${bytes} bytes`);
});

test("the loader never bundles Three.js into the first paint", () => {
  const loader = readFileSync(new URL("../static/js/product3d-loader.js", import.meta.url), "utf8");
  assert.ok(!/three/i.test(loader.replace(/Three\.js and no models/g, "")), "the loader contains no Three.js");
  assert.ok(/product3d\.js/.test(loader), "it loads the engine as a separate file");
  assert.ok(/saveData/.test(loader) && /webgl/i.test(loader), "it checks Save-Data and WebGL first");
  assert.ok(/IntersectionObserver/.test(loader), "the shelf waits until it is near the viewport");
  const engine = statSync(new URL("../static/js/product3d.js", import.meta.url)).size;
  assert.ok(engine > 100_000, "the engine is a real Three.js bundle");
});

test("the viewer's interactions are wired for mouse, touch and keyboard", () => {
  const source = readFileSync(new URL("../src/product3d.ts", import.meta.url), "utf8");
  assert.ok(/pointerdown/.test(source) && /pointermove/.test(source), "pointer drag");
  assert.ok(/pointers\.size >= 2/.test(source), "two-finger pinch");
  assert.ok(/wheel/.test(source), "wheel zoom");
  assert.ok(/ArrowLeft/.test(source) && /ArrowRight/.test(source), "keyboard turning");
  assert.ok(/prefers-reduced-motion/.test(source), "reduced motion is honoured");
  assert.ok(/forceContextLoss/.test(source), "contexts are released");
  assert.ok(/MAX_CONTEXTS/.test(source), "a cap on live renderers");
  assert.ok(/Escape/.test(source), "the viewer closes with Escape");
});

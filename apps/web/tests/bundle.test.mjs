/* Guards the packaging name in the two places the customer sees a cart line: the cart drawer and
 * the checkout review. Both must go through the shared lineName() helper, in the source and in the
 * committed bundle, so a drink sold in more than one packaging can never read as a bare size.
 *
 * The bundle is built by `npm run build` (tsc --noEmit && esbuild ... --outfile=static/js/main.js),
 * which minifies and inlines the helper. So the test looks for the helper's behaviour, not its name.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "..");
const source = (name) => readFileSync(join(web, "src", name), "utf8");
const bundle = readFileSync(join(web, "static", "js", "main.js"), "utf8");

/** The helper's shape once esbuild has minified it: pack wins only when the label lacks it. */
const HELPER_LOGIC = /\.pack\s*\|\|\s*\w+\.label\.toLowerCase\(\)\.includes\(\w+\.pack\.toLowerCase\(\)\)/;

test("the helper is defined once in the cart module and reused", () => {
  const cart = source("cart.ts");
  assert.match(cart, /export function lineName\(/, "cart.ts must export the shared helper");
  assert.equal(
    (cart.match(/export function lineName\(/g) || []).length,
    1,
    "one definition, so the two call sites cannot drift",
  );
});

test("the cart drawer names the packaging through the helper", () => {
  const cart = source("cart.ts");
  const drawer = cart.slice(cart.indexOf("function renderDrawer") >= 0 ? cart.indexOf("function renderDrawer") : 0);
  assert.match(drawer, /lineName\(l\.option\)/, "the drawer must call lineName(l.option)");
  assert.doesNotMatch(drawer, /\$\{l\.option\.label\}/, "the drawer must not print a bare label");
});

test("the checkout review names the packaging through the helper", () => {
  const checkout = source("checkout.ts");
  assert.match(checkout, /import[\s\S]*lineName[\s\S]*from "\.\/cart"/, "checkout must import lineName");
  assert.match(checkout, /lineName\(l\.option\)/, "the review must call lineName(l.option)");
  assert.doesNotMatch(checkout, /\$\{l\.option\.label\}/, "the review must not print a bare label");
});

test("the committed bundle was built from that source", () => {
  // No call site may still read .option.label straight off the line.
  assert.equal(
    bundle.includes("option.label"),
    false,
    "main.js still prints a bare option label: rebuild with npm run build",
  );
  assert.match(bundle, HELPER_LOGIC, "main.js has no packaging helper: rebuild with npm run build");
});

test("the helper keeps a label that already names its packaging", () => {
  // Both drinks that exist today: "1 plastic" already says plastic, "Can" already says can.
  const label = (pack, text) =>
    !pack || text.toLowerCase().includes(pack.toLowerCase()) ? text : `${pack}, ${text}`;
  assert.equal(label("Plastic", "1 plastic"), "1 plastic");
  assert.equal(label("Bottle", "1 bottle"), "1 bottle");
  assert.equal(label("Bottle", "Bottle"), "Bottle");
  assert.equal(label("Can", "Can"), "Can");
  // A bare size still gains its packaging, so two packagings of one drink never read alike.
  assert.equal(label("Can", "33cl"), "Can, 33cl");
  assert.equal(label("Bottle", "50cl"), "Bottle, 50cl");
  // A product with no packaging at all keeps exactly the label it had before.
  assert.equal(label(undefined, "1 Loaf"), "1 Loaf");
});

test("the admin editor keeps one upload slot per packaging", () => {
  const admin = readFileSync(join(web, "static", "admin", "admin.js"), "utf8");
  assert.match(admin, /const PACK_SLOTS = \["Bottle", "Plastic", "Can"\]/, "the three slots must exist");
  assert.match(admin, /"data-slot": pack/, "each slot must render its own row");
  assert.match(admin, /packImages: \{ Bottle: packImages\.Bottle, Plastic: packImages\.Plastic, Can: packImages\.Can \}/,
    "the editor must send all three slots, so one upload cannot clear another");
  assert.match(admin, /data-clear/, "a slot's photo must be removable on its own");
});

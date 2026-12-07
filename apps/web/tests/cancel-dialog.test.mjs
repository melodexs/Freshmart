/* Behaviour tests for static/js/cancel-order.js: the Freshmart dialog that replaced HTMX's
 * hx-confirm on the customer's Cancel order button.
 *
 * The rules the directive sets: opening the dialog changes nothing, Escape and the backdrop do
 * not cancel, Keep order sends nothing, Confirm sends exactly one request even on a double press,
 * a failure restores the controls, and a success closes the dialog.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(here, "..", "static", "js", "cancel-order.js"), "utf8");

function makeElement(id) {
  const classes = new Set();
  const listeners = {};
  return {
    id: id || "",
    textContent: "",
    innerHTML: "",
    hidden: false,
    disabled: false,
    focused: false,
    dataset: {},
    listeners,
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      contains: (c) => classes.has(c),
      toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)),
    },
    addEventListener(name, fn) {
      (listeners[name] = listeners[name] || []).push(fn);
    },
    focus() {
      this.focused = true;
    },
    click() {
      const event = {
        target: this,
        defaultPrevented: false,
        preventDefault() {
          this.defaultPrevented = true;
        },
        stopPropagation() {},
      };
      (listeners.click || []).forEach((fn) => fn(event));
      return event;
    },
  };
}

const IDS = [
  "cancelOrderOverlay",
  "cancelOrderRef",
  "cancelOrderTotal",
  "cancelOrderWhy",
  "cancelOrderRefund",
  "cancelOrderError",
  "cancelOrderKeep",
  "cancelOrderConfirm",
  "cancelOrderClose",
  "ordersList",
];

function load(submit) {
  const nodes = new Map(IDS.map((id) => [id, makeElement(id)]));
  const doc = {
    listeners: {},
    getElementById: (id) => nodes.get(id) || null,
    addEventListener(name, fn) {
      (doc.listeners[name] = doc.listeners[name] || []).push(fn);
    },
  };
  // Load the script with no document at all, so its browser auto-wiring is skipped and this test
  // wires the dialog explicitly with the fake document and a fake submit.
  const window = { document: {} };
  const context = vm.createContext({ window, document: {}, Promise, console });
  vm.runInContext(source, context, { filename: "cancel-order.js" });
  const api = window.freshmartCancelDialog.wire(doc, { submit });
  return { api, doc, nodes, window };
}

/** A Cancel order button as the template renders it. */
function cancelButton(overrides = {}) {
  const button = makeElement();
  button.dataset = {
    orderId: "FM6AD366F4",
    orderTotal: "₦3,100",
    orderRefund: "",
    ...overrides,
  };
  button.closest = (selector) => (selector === "[data-fm-cancel]" ? button : null);
  return button;
}

function pressCancel(button, doc) {
  const event = {
    target: button,
    defaultPrevented: false,
    preventDefault() {
      this.defaultPrevented = true;
    },
  };
  (doc.listeners.click || []).forEach((fn) => fn(event));
  return event;
}

const tick = () => new Promise((r) => setImmediate(r));

test("opening the dialog sends nothing", () => {
  const calls = [];
  const { doc, nodes } = load(async (id) => calls.push(id));
  pressCancel(cancelButton(), doc);
  assert.equal(calls.length, 0);
  assert.ok(nodes.get("cancelOrderOverlay").classList.contains("show"));
  assert.equal(nodes.get("cancelOrderRef").textContent, "FM6AD366F4");
  assert.equal(nodes.get("cancelOrderTotal").textContent, "₦3,100");
});

test("Keep order closes the dialog and sends nothing", () => {
  const calls = [];
  const { doc, nodes } = load(async (id) => calls.push(id));
  pressCancel(cancelButton(), doc);
  nodes.get("cancelOrderKeep").click();
  assert.equal(calls.length, 0);
  assert.ok(!nodes.get("cancelOrderOverlay").classList.contains("show"));
});

test("the close button closes the dialog and sends nothing", () => {
  const calls = [];
  const { doc, nodes } = load(async (id) => calls.push(id));
  pressCancel(cancelButton(), doc);
  nodes.get("cancelOrderClose").click();
  assert.equal(calls.length, 0);
  assert.ok(!nodes.get("cancelOrderOverlay").classList.contains("show"));
});

test("Escape closes the dialog without cancelling and does not bubble to the page", () => {
  const calls = [];
  const { doc, nodes } = load(async (id) => calls.push(id));
  pressCancel(cancelButton(), doc);
  const event = {
    key: "Escape",
    defaultPrevented: false,
    stopped: false,
    preventDefault() {
      this.defaultPrevented = true;
    },
    stopPropagation() {
      this.stopped = true;
    },
  };
  const capture = (doc.listeners.keydown || [])[0];
  capture(event);
  assert.equal(calls.length, 0);
  assert.ok(!nodes.get("cancelOrderOverlay").classList.contains("show"));
  assert.ok(event.stopped, "the page's own Escape handler must not also close the order list");
});

test("a backdrop click closes without cancelling; a click inside does not", () => {
  const calls = [];
  const { doc, nodes } = load(async (id) => calls.push(id));
  const overlay = nodes.get("cancelOrderOverlay");
  pressCancel(cancelButton(), doc);
  const inside = { target: nodes.get("cancelOrderConfirm"), preventDefault() {} };
  (overlay.listeners.click || []).forEach((fn) => fn(inside));
  assert.ok(overlay.classList.contains("show"));
  (overlay.listeners.click || []).forEach((fn) => fn({ target: overlay }));
  assert.ok(!overlay.classList.contains("show"));
  assert.equal(calls.length, 0);
});

test("Confirm sends exactly one request, even on a double press", async () => {
  const calls = [];
  let release;
  const { doc, nodes } = load(
    (id) =>
      new Promise((resolve) => {
        calls.push(id);
        release = resolve;
      })
  );
  pressCancel(cancelButton(), doc);
  const confirm = nodes.get("cancelOrderConfirm");
  confirm.click();
  confirm.click();
  confirm.click();
  await tick();
  assert.deepEqual([...calls], ["FM6AD366F4"]);
  assert.equal(confirm.disabled, true);
  assert.equal(nodes.get("cancelOrderKeep").disabled, true);
  assert.equal(confirm.textContent, "Cancelling…");
  release();
  await tick();
  await tick();
  assert.ok(!nodes.get("cancelOrderOverlay").classList.contains("show"));
});

test("a failure restores the controls and explains itself", async () => {
  const { doc, nodes } = load(async () => {
    throw new Error("The store could not cancel that order just now. Please try again.");
  });
  pressCancel(cancelButton(), doc);
  nodes.get("cancelOrderConfirm").click();
  await tick();
  await tick();
  const confirm = nodes.get("cancelOrderConfirm");
  assert.equal(confirm.disabled, false);
  assert.equal(nodes.get("cancelOrderKeep").disabled, false);
  assert.equal(confirm.textContent, "Confirm cancellation");
  assert.equal(nodes.get("cancelOrderError").hidden, false);
  assert.match(nodes.get("cancelOrderError").textContent, /could not cancel/);
  assert.ok(nodes.get("cancelOrderOverlay").classList.contains("show"), "stays open to retry");
});

test("a retry after a failure can succeed and closes the dialog", async () => {
  let attempt = 0;
  const { doc, nodes } = load(async () => {
    attempt += 1;
    if (attempt === 1) throw new Error("Network hiccup");
  });
  pressCancel(cancelButton(), doc);
  nodes.get("cancelOrderConfirm").click();
  await tick();
  await tick();
  nodes.get("cancelOrderConfirm").click();
  await tick();
  await tick();
  assert.equal(attempt, 2);
  assert.ok(!nodes.get("cancelOrderOverlay").classList.contains("show"));
});

test("a prepaid order is told about the refund", () => {
  const { doc, nodes } = load(async () => {});
  pressCancel(cancelButton({ orderRefund: "This order was paid ahead." }), doc);
  assert.equal(nodes.get("cancelOrderRefund").hidden, false);
});

test("a pay-on-delivery order is not", () => {
  const { doc, nodes } = load(async () => {});
  pressCancel(cancelButton(), doc);
  assert.equal(nodes.get("cancelOrderRefund").hidden, true);
});

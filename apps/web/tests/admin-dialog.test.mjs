/* Behaviour tests for static/admin/dialog.js: the Freshmart replacement for window.confirm.
 *
 * These cover the rules the directive sets: opening changes nothing, Escape and the backdrop do
 * not confirm, the action runs exactly once even on a double click, a failure keeps the dialog
 * open with a message, and a retry can then succeed.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(here, "..", "static", "admin", "dialog.js"), "utf8");

function makeElement(tag) {
  return {
    tagName: tag.toUpperCase(),
    className: "",
    textContent: "",
    hidden: false,
    disabled: false,
    type: "",
    id: "",
    parentNode: null,
    children: [],
    attributes: {},
    listeners: {},
    setAttribute(name, value) {
      this.attributes[name] = String(value);
    },
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this.attributes, name) ? this.attributes[name] : null;
    },
    addEventListener(name, fn) {
      (this.listeners[name] = this.listeners[name] || []).push(fn);
    },
    click() {
      const event = { defaultPrevented: false, target: this,
        preventDefault() { this.defaultPrevented = true; } };
      (this.listeners.click || []).forEach((fn) => fn(event));
      return event;
    },
    appendChild(child) {
      if (child.parentNode) child.parentNode.removeChild(child);
      child.parentNode = this;
      this.children.push(child);
      return child;
    },
    removeChild(child) {
      this.children = this.children.filter((c) => c !== child);
      child.parentNode = null;
      return child;
    },
    focus() {
      this.focused = true;
    },
  };
}

function load() {
  const body = makeElement("body");
  const doc = {
    body,
    createElement: (tag) => makeElement(tag),
    addEventListener(name, fn) {
      (doc.listeners[name] = doc.listeners[name] || []).push(fn);
    },
    removeEventListener(name, fn) {
      doc.listeners[name] = (doc.listeners[name] || []).filter((f) => f !== fn);
    },
    listeners: {},
  };
  const window = { document: doc };
  const context = vm.createContext({ window, document: doc, Promise, console });
  vm.runInContext(source, context, { filename: "dialog.js" });
  return { dialog: window.freshmartDialog, body, doc };
}

const find = (node, className) => {
  if (node.className === className) return node;
  for (const child of node.children || []) {
    const hit = find(child, className);
    if (hit) return hit;
  }
  return null;
};

const tick = () => new Promise((r) => setImmediate(r));

function open(extra = {}) {
  const { dialog, body, doc } = load();
  const calls = [];
  const promise = dialog.confirm({
    title: "Cancel this order?",
    orderRef: "FM6AD366F4",
    message: "The order is cancelled and its stock goes back on the shelf.",
    confirmLabel: "Yes, cancel order",
    cancelLabel: "Keep order",
    busyLabel: "Cancelling…",
    action: async () => {
      calls.push("cancel");
    },
    ...extra,
  });
  const backdrop = body.children[body.children.length - 1];
  return { promise, calls, body, doc, backdrop,
    confirmBtn: find(backdrop, "btn primary fm-dialog-confirm"),
    cancelBtn: find(backdrop, "btn fm-dialog-cancel"),
    error: find(backdrop, "fm-dialog-error") };
}

test("the dialog shows the order reference and opens without acting", async () => {
  const { promise, calls, backdrop, body } = open();
  assert.equal(calls.length, 0);
  assert.equal(find(backdrop, "fm-dialog-ref-value").textContent, "FM6AD366F4");
  assert.match(find(backdrop, "fm-dialog-title").textContent, /cancel/i);
  const dialog = find(backdrop, "fm-dialog");
  assert.equal(dialog.getAttribute("role"), "dialog");
  assert.equal(dialog.getAttribute("aria-modal"), "true");
  body.removeChild(backdrop);
  await tick();
  assert.equal(promise instanceof Promise, true);
});

test("Keep order closes the dialog and never calls the endpoint", async () => {
  const { promise, calls, cancelBtn, body } = open();
  cancelBtn.click();
  assert.equal(await promise, false);
  assert.equal(calls.length, 0);
  assert.equal(body.children.length, 0);
});

test("Escape closes without cancelling", async () => {
  const { promise, calls, doc, body } = open();
  doc.listeners.keydown[0]({ key: "Escape", preventDefault() {} });
  assert.equal(await promise, false);
  assert.equal(calls.length, 0);
  assert.equal(body.children.length, 0);
});

test("a backdrop click closes; a click inside the dialog does not", async () => {
  const { promise, calls, backdrop, body } = open();
  const inside = find(backdrop, "fm-dialog");
  backdrop.listeners.click.forEach((fn) => fn({ target: inside }));
  assert.equal(body.children.length, 1, "an inside click leaves the dialog open");
  assert.equal(calls.length, 0);
  backdrop.listeners.click.forEach((fn) => fn({ target: backdrop }));
  assert.equal(await promise, false);
  assert.equal(calls.length, 0);
  assert.equal(body.children.length, 0);
});

test("confirm runs the action exactly once, even on a double click", async () => {
  let finish;
  const { promise, calls, confirmBtn, body } = open({
    action: () => new Promise((resolve) => { calls.push("cancel"); finish = resolve; }),
  });
  confirmBtn.click();
  confirmBtn.click();
  confirmBtn.click();
  await tick();
  assert.equal(calls.length, 1);
  assert.equal(confirmBtn.disabled, true);
  assert.equal(confirmBtn.textContent, "Cancelling…");
  finish();
  await tick();
  assert.equal(await promise, true);
  assert.equal(body.children.length, 0);
});

test("a failed cancellation keeps the dialog open, explains, and can be retried", async () => {
  let attempt = 0;
  const { promise, confirmBtn, error, body } = open({
    action: async () => {
      attempt += 1;
      if (attempt === 1) throw new Error("Order not found.");
    },
  });
  confirmBtn.click();
  await tick();
  await tick();
  assert.equal(attempt, 1);
  assert.equal(body.children.length, 1, "still open");
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, "Order not found.");
  assert.equal(confirmBtn.disabled, false);
  assert.equal(confirmBtn.textContent, "Yes, cancel order");

  confirmBtn.click();
  await tick();
  await tick();
  assert.equal(attempt, 2);
  assert.equal(await promise, true);
  assert.equal(body.children.length, 0);
});

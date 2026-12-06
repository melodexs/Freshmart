/* Behaviour tests for static/js/confirm-panel.js: run with `node --test tests/`.
 *
 * The point of these tests is the one thing the screenshot cannot prove: the two numbers are
 * separate, each copy button copies only its own value, and the labels never cross over.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(here, "..", "static", "js", "confirm-panel.js"), "utf8");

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
      const event = {
        defaultPrevented: false,
        preventDefault() {
          this.defaultPrevented = true;
        },
      };
      if (typeof this.onclick === "function") this.onclick(event);
      (this.listeners.click || []).forEach((fn) => fn(event));
      return event;
    },
    appendChild(child) {
      if (child.parentNode) child.parentNode.removeChild(child);
      child.parentNode = this;
      this.children.push(child);
      return child;
    },
    replaceChildren(...kids) {
      this.children.forEach((c) => {
        c.parentNode = null;
      });
      this.children = [];
      kids.forEach((k) => this.appendChild(k));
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

const IDS = [
  "confirmText",
  "payCard",
  "payRows",
  "copyAccount",
  "refValue",
  "copyRef",
  "confirmNote",
];

function load() {
  const registry = {};
  const body = makeElement("body");
  const doc = {
    body,
    createElement: (tag) => makeElement(tag),
    getElementById: (id) => registry[id] || null,
  };
  IDS.forEach((id) => {
    const el = makeElement("div");
    el.id = id;
    registry[id] = el;
    body.appendChild(el);
  });
  // Match the real markup: the rows and the copy button live inside their card.
  const heading = makeElement("h3");
  heading.textContent = "Payment details";
  registry.payCard.appendChild(heading);
  registry.payCard.appendChild(registry.payRows);
  registry.payCard.appendChild(registry.copyAccount);
  const refHeading = makeElement("h3");
  refHeading.textContent = "Your order reference";
  registry.refCard = makeElement("div");
  registry.refCard.appendChild(refHeading);
  registry.refCard.appendChild(registry.refValue);
  registry.refCard.appendChild(registry.copyRef);
  const window = { document: doc, setTimeout };
  const context = vm.createContext({ window, document: doc, setTimeout, Promise, console });
  vm.runInContext(source, context, { filename: "confirm-panel.js" });
  return { panel: window.freshmartConfirmPanel, registry, doc };
}

const BANK = { bank: "PalmPay", accountName: "Okwudiri Christian Onwe", accountNumber: "8130055678" };

function beforeData(overrides = {}) {
  return {
    orderId: "FM6AD366F4",
    amountText: "₦900",
    payMethod: "before",
    bank: BANK,
    payment: null,
    ...overrides,
  };
}

function allText(node, out = []) {
  if (node.textContent) out.push(node.textContent);
  (node.children || []).forEach((c) => allText(c, out));
  return out;
}

test("bank transfer: payment details and order reference are separate sections", () => {
  const { panel, registry } = load();
  const out = panel.render(beforeData(), { copy: async () => true });

  assert.equal(out.payment.number, "8130055678");
  assert.equal(out.reference, "FM6AD366F4");
  assert.notEqual(out.payment.number, out.reference);
  assert.equal(registry.payCard.hidden, false);
  assert.equal(registry.refValue.textContent, "FM6AD366F4");

  const labels = allText(registry.payRows);
  assert.deepEqual(labels.slice(0, 6), ["Bank", "PalmPay", "Account name", "Okwudiri Christian Onwe", "Account number", "8130055678"]);

  // The instruction points at both sections without merging the two numbers.
  assert.match(registry.confirmNote.textContent, /Payment Details/);
  assert.match(registry.confirmNote.textContent, /Order Reference/);
  assert.match(registry.confirmNote.textContent, /₦900/);
});

test("each copy button copies only its own value", async () => {
  const { panel, registry } = load();
  const copied = [];
  panel.render(beforeData(), {
    copy: async (text) => {
      copied.push(text);
      return true;
    },
  });

  await registry.copyAccount.click();
  await new Promise((r) => setImmediate(r));
  assert.deepEqual(copied, ["8130055678"]);
  assert.equal(registry.copyAccount.textContent, "Copied ✓");

  await registry.copyRef.click();
  await new Promise((r) => setImmediate(r));
  assert.deepEqual(copied, ["8130055678", "FM6AD366F4"]);
  assert.equal(registry.copyRef.textContent, "Copied ✓");

  // The account number is never copied with the reference, and the reference never with the account.
  assert.ok(!copied.includes("8130055678 FM6AD366F4"));
});

test("a refused clipboard keeps the label usable and says what to do", async () => {
  const { panel, registry } = load();
  panel.render(beforeData(), { copy: async () => false });
  await registry.copyRef.click();
  await new Promise((r) => setImmediate(r));
  assert.match(registry.copyRef.textContent, /Ctrl\+C/);
});

test("pay on delivery hides the payment card and says who is paid", () => {
  const { panel, registry } = load();
  const out = panel.render(beforeData({ payMethod: "arrival" }), { copy: async () => true });
  assert.equal(out.showPayment, false);
  assert.equal(registry.payCard.hidden, true);
  assert.equal(registry.refValue.textContent, "FM6AD366F4");
  assert.match(registry.confirmNote.textContent, /pay the rider/i);
});

test("a one-time account is shown as the payment account, not as the reference", () => {
  const { panel, registry } = load();
  const out = panel.render(
    beforeData({
      payment: {
        bank: "Sterling Bank",
        accountName: "OGS / FM6AD366F4",
        accountNumber: "9001234567",
      },
    }),
    { copy: async () => true },
  );
  assert.equal(out.payment.number, "9001234567");
  assert.equal(out.reference, "FM6AD366F4");
  assert.equal(registry.refValue.textContent, "FM6AD366F4");
  const labels = allText(registry.payRows);
  assert.ok(labels.includes("9001234567"));
  assert.match(registry.confirmNote.textContent, /confirm it automatically/i);
});

test("labels never call the account number an order number, or the reverse", () => {
  const { panel, registry } = load();
  panel.render(beforeData(), { copy: async () => true });
  const accountText = allText(registry.payCard).join(" ").toLowerCase();
  const refText = allText(registry.refValue).join(" ").toLowerCase();
  assert.match(accountText, /account number/);
  assert.ok(!/order/.test(accountText.replace(/account number/g, "")));
  assert.equal(refText.trim(), "fm6ad366f4");
});

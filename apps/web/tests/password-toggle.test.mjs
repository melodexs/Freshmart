/* Behaviour test for static/js/password-toggle.js, run with: node --test tests/
 *
 * A tiny fake DOM is enough because the script only uses createElement, querySelectorAll,
 * insertBefore/appendChild, setAttribute/getAttribute and addEventListener. No jsdom dependency.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(here, "..", "static", "js", "password-toggle.js"), "utf8");

function makeElement(tag) {
  return {
    tagName: tag.toUpperCase(),
    type: undefined,
    className: "",
    innerHTML: "",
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
      const event = { defaultPrevented: false, stopped: false,
        preventDefault() { this.defaultPrevented = true; },
        stopPropagation() { this.stopped = true; } };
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
    insertBefore(child, ref) {
      if (child.parentNode) child.parentNode.removeChild(child);
      const at = this.children.indexOf(ref);
      this.children.splice(at === -1 ? this.children.length : at, 0, child);
      child.parentNode = this;
      return child;
    },
  };
}

function makeDocument(inputs) {
  const body = makeElement("body");
  const doc = makeElement("html");
  doc.body = body;
  // "loading" keeps the auto-init waiting for DOMContentLoaded, so each test drives init().
  doc.readyState = "loading";
  doc.createElement = (tag) => makeElement(tag);
  doc.querySelectorAll = (selector) => {
    if (selector !== 'input[type="password"]') return [];
    return inputs.filter((i) => i.type === "password");
  };
  doc.addEventListener = () => {};
  return doc;
}

function load(inputs) {
  const document = makeDocument(inputs);
  const window = { document };
  const context = vm.createContext({ window, document, MutationObserver: undefined, console });
  vm.runInContext(source, context, { filename: "password-toggle.js" });
  return { window, document };
}

function passwordInput() {
  const input = makeElement("input");
  input.type = "password";
  input.setAttribute("type", "password");
  return input;
}

test("adds a button to each password field and keeps it masked", () => {
  const input = passwordInput();
  const field = makeElement("div");
  field.appendChild(input);
  const { window } = load([input]);

  assert.equal(window.freshmartPasswordToggle.init(), 1);
  const wrap = input.parentNode;
  assert.equal(wrap.className, "fm-pw-wrap");
  const button = wrap.children.find((c) => c.tagName === "BUTTON");
  assert.ok(button, "a toggle button was added");
  assert.equal(button.type, "button", "never a submit button");
  assert.equal(button.getAttribute("aria-label"), "Show password");
  assert.equal(button.getAttribute("aria-pressed"), "false");
  assert.equal(input.type, "password");
});

test("clicking reveals, clicking again masks", () => {
  const input = passwordInput();
  const field = makeElement("div");
  field.appendChild(input);
  const { window } = load([input]);
  window.freshmartPasswordToggle.init();
  const button = input.parentNode.children.find((c) => c.tagName === "BUTTON");

  const first = button.click();
  assert.equal(first.defaultPrevented, true, "the click never reaches the form");
  assert.equal(input.type, "text");
  assert.equal(button.getAttribute("aria-label"), "Hide password");
  assert.equal(button.getAttribute("aria-pressed"), "true");

  button.click();
  assert.equal(input.type, "password");
  assert.equal(button.getAttribute("aria-label"), "Show password");
  assert.equal(button.getAttribute("aria-pressed"), "false");
});

test("the control does not submit the form it sits in", () => {
  const input = passwordInput();
  const form = makeElement("form");
  let submits = 0;
  form.addEventListener("submit", () => { submits += 1; });
  form.appendChild(input);
  const { window } = load([input]);
  window.freshmartPasswordToggle.init();
  const button = input.parentNode.children.find((c) => c.tagName === "BUTTON");

  button.click();
  button.click();
  assert.equal(submits, 0);
  assert.equal(button.type, "button");
});

test("initialising twice does not wrap a field twice", () => {
  const input = passwordInput();
  const field = makeElement("div");
  field.appendChild(input);
  const { window } = load([input]);
  assert.equal(window.freshmartPasswordToggle.init(), 1);
  assert.equal(window.freshmartPasswordToggle.init(), 0);
  assert.equal(input.parentNode.children.filter((c) => c.tagName === "BUTTON").length, 1);
});

test("non-password fields are left alone", () => {
  const email = makeElement("input");
  email.type = "email";
  const field = makeElement("div");
  field.appendChild(email);
  const { window } = load([email]);
  assert.equal(window.freshmartPasswordToggle.init(), 0);
  assert.equal(email.parentNode, field);
});

test("a form inserted after load gets one control, not two", () => {
  // A live registry stands in for the page: querySelectorAll sees whatever has been added.
  const registry = [];
  const doc = makeDocument(registry);
  const host = doc.createElement("div");
  doc.body.appendChild(host);
  const { window } = load(registry);
  const add = () => {
    const input = doc.createElement("input");
    input.type = "password";
    host.appendChild(input);
    registry.push(input);
    return input;
  };
  const first = add();
  assert.equal(window.freshmartPasswordToggle.init(), 1);
  // An HTMX swap adds a second field later; the script scans again, as it does after a swap.
  const swapped = add();
  assert.equal(window.freshmartPasswordToggle.init(), 1);
  assert.equal(window.freshmartPasswordToggle.init(), 0);
  assert.equal(first.parentNode.tagName, "SPAN");
  assert.equal(swapped.parentNode.tagName, "SPAN");
});

/* Behaviour tests for static/js/variants.js: the packaging selector on a drink's page.
 *
 * The rules from the directive: only the packagings a drink really sells are shown, choosing one
 * narrows the sizes to it, the photo and price follow the chosen variant, a variant without its
 * own photo keeps the product photo instead of pretending, and the existing cart selector is the
 * thing that changes so the cart line follows automatically.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(here, "..", "static", "js", "variants.js"), "utf8");

function matches(el, sel) {
  if (!el || !el.tagName) return false;
  if (sel.startsWith("#")) return el.attrs.id === sel.slice(1);
  if (sel.startsWith(".")) return el.classes.has(sel.slice(1));
  if (sel.startsWith("[")) return sel.slice(1, -1) in el.attrs;
  return el.tagName === sel.toUpperCase();
}

function findAll(root, sel) {
  const parts = sel.split(" ");
  let current = [root];
  for (const part of parts) {
    const next = [];
    for (const node of current) {
      for (const child of node.children) {
        if (matches(child, part)) next.push(child);
        next.push(...findAll(child, part));
      }
    }
    current = next;
  }
  return current;
}

function el(tag, attrs = {}) {
  const node = {
    tagName: tag.toUpperCase(),
    attrs: { ...attrs },
    children: [],
    listeners: {},
    classes: new Set((attrs.class || "").split(" ").filter(Boolean)),
    textContent: attrs.text || "",
    hidden: false,
    disabled: false,
    selectedIndex: 0,
    options: [],
    getAttribute(k) {
      return k in node.attrs ? node.attrs[k] : null;
    },
    setAttribute(k, v) {
      node.attrs[k] = String(v);
    },
    addEventListener(t, fn) {
      (node.listeners[t] = node.listeners[t] || []).push(fn);
    },
    dispatchEvent(ev) {
      for (const fn of node.listeners[ev.type] || []) fn(ev);
      return true;
    },
    classList: {
      toggle(c, on) {
        if (on) node.classes.add(c);
        else node.classes.delete(c);
      },
      add(c) {
        node.classes.add(c);
      },
      contains(c) {
        return node.classes.has(c);
      },
    },
    replaceChildren(...kids) {
      node.children = kids;
    },
    append(...kids) {
      node.children.push(...kids);
    },
    querySelector(sel) {
      return findAll(node, sel)[0] || null;
    },
    querySelectorAll(sel) {
      return findAll(node, sel);
    },
    closest() {
      return node.parentCard || node;
    },
  };
  return node;
}

function option(index, label, pack, price, image) {
  const o = el("option", { "data-price": String(price), "data-pack": pack || "", "data-image": image || "" });
  o.textContent = label;
  o.value = String(index);
  return o;
}

/* A product page: media (with the product photo), packaging chips, size select, price. */
function page({ packs, options, basePhoto, packImages = {}, coming = [] }) {
  const document = { children: [] };
  const body = el("body");
  document.children.push(body);

  const card = el("div", { class: "pdp-card" });
  const media = el("div", { class: "pdp-media", id: "pdpMedia", "data-base-photo": basePhoto || "" });
  const thumb = el("div", { class: "thumb" });
  const img = el("img", { class: "art photo", src: basePhoto || "" });
  thumb.append(img);
  media.append(thumb);
  card.append(media);

  const group = el("div", { class: "pack-select", "data-pack-group": "" });
  for (const p of packs) {
    const soon = coming.includes(p);
    group.append(el("button", {
      class: "pack-chip" + (soon ? " soon" : ""),
      "data-pack": p,
      "data-pack-image": packImages[p] || "",
      "data-available": soon ? "false" : "true",
      disabled: soon ? "true" : undefined,
    }));
  }
  card.append(group);

  const select = el("select", { "data-pack-select": "" });
  options.forEach((o, i) => select.options.push(option(i, o.label, o.pack, o.price, o.image)));
  card.append(select);

  const priceRow = el("div", { class: "pdp-price-row" });
  const price = el("div", { class: "price" });
  price.textContent = "₦" + options[0].price.toLocaleString("en-NG");
  priceRow.append(price);
  card.append(priceRow);

  body.append(card);
  // closest() in the real DOM walks up to the card; the fake nodes just point at it
  group.parentCard = card;
  select.parentCard = card;
  media.parentCard = card;

  const unit = el("div", { id: "pdpUnit" });
  unit.hidden = true;
  body.append(unit);

  document.getElementById = (id) => findAll(body, `#${id}`)[0] || null;
  document.querySelector = (sel) => findAll(body, sel)[0] || null;
  document.querySelectorAll = (sel) => findAll(body, sel);
  document.addEventListener = () => {};
  // "loading" keeps the script's own bootstrap waiting, so each test starts it exactly once
  document.readyState = "loading";
  document.createElement = (tag) => el(tag);

  const context = {
    document,
    globalThis: {},
    Event: class {
      constructor(type) {
        this.type = type;
      }
    },
    Array,
    Number,
    String,
    Object,
  };
  vm.createContext(context);
  vm.runInContext(source, context);
  return { context, group, select, media, img, price, unit, document, card, chips: group.children };
}

const DESPERADO = {
  packs: ["Bottle", "Can"],
  basePhoto: "/media/imbottleproduct",
  options: [
    { label: "Bottle", pack: "Bottle", price: 1000, image: "" },
    { label: "Can", pack: "Can", price: 1200, image: "/media/imcandec15" },
  ],
};

test("choosing a packaging narrows the sizes to that packaging", () => {
  const { context, group, select } = page(DESPERADO);
  context.globalThis.FreshmartVariants.initVariants(context.document);
  const canChip = group.children.find((c) => c.getAttribute("data-pack") === "Can");
  canChip.dispatchEvent({ type: "click" });

  const shown = select.options.filter((o) => !o.hidden);
  assert.equal(shown.length, 1);
  assert.equal(shown[0].getAttribute("data-pack"), "Can");
  assert.equal(select.selectedIndex, 1);
});

test("the chosen packaging is the one the cart will use", () => {
  const { context, group, select } = page(DESPERADO);
  context.globalThis.FreshmartVariants.initVariants(context.document);
  let changes = 0;
  select.addEventListener("change", () => changes++);
  group.children.find((c) => c.getAttribute("data-pack") === "Can").dispatchEvent({ type: "click" });
  assert.equal(changes, 1, "the existing size select must fire change so the cart follows");
  assert.equal(select.selectedIndex, 1);
});

test("the photo changes to the variant's own picture", () => {
  const { context, group, img } = page(DESPERADO);
  context.globalThis.FreshmartVariants.initVariants(context.document);
  assert.equal(img.getAttribute("src"), "/media/imbottleproduct", "starts on the product photo");
  group.children.find((c) => c.getAttribute("data-pack") === "Can").dispatchEvent({ type: "click" });
  assert.equal(img.getAttribute("src"), "/media/imcandec15");
});

test("the price follows the chosen packaging", () => {
  const { context, group, price } = page(DESPERADO);
  context.globalThis.FreshmartVariants.initVariants(context.document);
  group.children.find((c) => c.getAttribute("data-pack") === "Can").dispatchEvent({ type: "click" });
  assert.equal(price.textContent, "₦1,200");
  group.children.find((c) => c.getAttribute("data-pack") === "Bottle").dispatchEvent({ type: "click" });
  assert.equal(price.textContent, "₦1,000");
});

test("a variant with no photo of its own keeps the product photo rather than faking one", () => {
  const { context, group, img } = page(DESPERADO);
  context.globalThis.FreshmartVariants.initVariants(context.document);
  group.children.find((c) => c.getAttribute("data-pack") === "Can").dispatchEvent({ type: "click" });
  assert.equal(img.getAttribute("src"), "/media/imcandec15");
  group.children.find((c) => c.getAttribute("data-pack") === "Bottle").dispatchEvent({ type: "click" });
  assert.equal(img.getAttribute("src"), "/media/imbottleproduct");
});

test("the chosen packaging is marked for the customer", () => {
  const { context, group } = page(DESPERADO);
  context.globalThis.FreshmartVariants.initVariants(context.document);
  group.children.find((c) => c.getAttribute("data-pack") === "Can").dispatchEvent({ type: "click" });
  assert.equal(group.children[0].getAttribute("aria-checked"), "false");
  assert.equal(group.children[1].getAttribute("aria-checked"), "true");
  assert.equal(group.children[1].classList.contains("on"), true);
  assert.equal(group.children[0].classList.contains("on"), false);
});

test("a single-packaging drink starts on that packaging", () => {
  const { context, group, img } = page({
    packs: ["Plastic"],
    basePhoto: "/media/imcokeplastic",
    options: [
      { label: "1 plastic", pack: "Plastic", price: 500, image: "" },
      { label: "6 plastics", pack: "Plastic", price: 3000, image: "" },
    ],
  });
  context.globalThis.FreshmartVariants.initVariants(context.document);
  assert.equal(group.children.length, 1);
  assert.equal(group.children[0].getAttribute("aria-checked"), "true");
  assert.equal(img.getAttribute("src"), "/media/imcokeplastic");
});

test("going back to the first packaging restores its own photo", () => {
  const { context, document, select, chips, img } = page({
    packs: ["Bottle", "Can"],
    options: [
      { label: "Bottle", pack: "Bottle", price: 1000, image: "/media/imbottle1" },
      { label: "Can", pack: "Can", price: 1000, image: "/media/imcan00002" },
    ],
    basePhoto: "/media/improduct",
  });
  context.globalThis.FreshmartVariants.initVariants(document);
  chips.find((c) => c.getAttribute("data-pack") === "Can").dispatchEvent({ type: "click" });
  assert.equal(img.getAttribute("src"), "/media/imcan00002");
  chips.find((c) => c.getAttribute("data-pack") === "Bottle").dispatchEvent({ type: "click" });
  assert.equal(img.getAttribute("src"), "/media/imbottle1");
  assert.equal(select.selectedIndex, 0);
});

test("each packaging shows its own photo slot", () => {
  const { context, document, chips, img } = page({
    packs: ["Plastic", "Bottle", "Can"],
    options: [{ label: "1 plastic", pack: "Plastic", price: 500 }],
    basePhoto: "/media/improduct",
    packImages: { Plastic: "/media/implastic1", Bottle: "/media/imbottle11", Can: "/media/imcan00001" },
  });
  context.globalThis.FreshmartVariants.initVariants(document);
  for (const [pack, expected] of [
    ["Plastic", "/media/implastic1"],
    ["Bottle", "/media/imbottle11"],
    ["Can", "/media/imcan00001"],
    ["Plastic", "/media/implastic1"],
  ]) {
    chips.find((c) => c.getAttribute("data-pack") === pack).dispatchEvent({ type: "click" });
    assert.equal(img.getAttribute("src"), expected, pack + " should show its own photo");
  }
});

test("a packaging with no photo yet keeps the product photo", () => {
  const { context, document, chips, img } = page({
    packs: ["Bottle", "Can"],
    options: [
      { label: "Bottle", pack: "Bottle", price: 1000 },
      { label: "Can", pack: "Can", price: 1000 },
    ],
    basePhoto: "/media/improduct",
    packImages: { Bottle: "/media/imbottle11" },
  });
  context.globalThis.FreshmartVariants.initVariants(document);
  chips.find((c) => c.getAttribute("data-pack") === "Can").dispatchEvent({ type: "click" });
  assert.equal(img.getAttribute("src"), "/media/improduct", "no slot photo means the product photo");
  chips.find((c) => c.getAttribute("data-pack") === "Bottle").dispatchEvent({ type: "click" });
  assert.equal(img.getAttribute("src"), "/media/imbottle11");
});

test("the packaging slot wins over a photo on the size itself", () => {
  const { context, document, chips, img } = page({
    packs: ["Can"],
    options: [{ label: "33cl", pack: "Can", price: 600, image: "/media/imsizeonly" }],
    basePhoto: "/media/improduct",
    packImages: { Can: "/media/imcan00001" },
  });
  context.globalThis.FreshmartVariants.initVariants(document);
  chips.find((c) => c.getAttribute("data-pack") === "Can").dispatchEvent({ type: "click" });
  assert.equal(img.getAttribute("src"), "/media/imcan00001");
});

test("a packaging that is only coming cannot be chosen", () => {
  const { context, document, chips, img } = page({
    packs: ["Plastic", "Bottle", "Can"],
    options: [{ label: "1 plastic", pack: "Plastic", price: 500 }],
    basePhoto: "/media/improduct",
    packImages: { Plastic: "/media/implastic1" },
    coming: ["Bottle", "Can"],
  });
  context.globalThis.FreshmartVariants.initVariants(document);
  assert.equal(img.getAttribute("src"), "/media/implastic1", "it opens on the packaging it sells");
  for (const pack of ["Bottle", "Can"]) {
    chips.find((c) => c.getAttribute("data-pack") === pack).dispatchEvent({ type: "click" });
    assert.equal(img.getAttribute("src"), "/media/implastic1", pack + " must not take over the page");
    assert.equal(
      chips.find((c) => c.getAttribute("data-pack") === "Plastic").getAttribute("aria-checked"),
      "true",
      "the buyable packaging stays chosen",
    );
  }
});

test("the page opens on the first packaging that can be bought", () => {
  const { context, document, chips, img, select } = page({
    packs: ["Plastic", "Bottle", "Can"],
    options: [{ label: "1 bottle", pack: "Bottle", price: 700 }],
    basePhoto: "/media/improduct",
    packImages: { Bottle: "/media/imbottle11" },
    coming: ["Plastic", "Can"],
  });
  context.globalThis.FreshmartVariants.initVariants(document);
  assert.equal(img.getAttribute("src"), "/media/imbottle11", "bottle is the one it sells");
  assert.equal(
    chips.find((c) => c.getAttribute("data-pack") === "Bottle").getAttribute("aria-checked"),
    "true",
  );
  assert.equal(select.options[select.selectedIndex].textContent, "1 bottle");
});

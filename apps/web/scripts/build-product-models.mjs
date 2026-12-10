/**
 * Builds the storefront's 3D product models as binary glTF (.glb) files.
 *
 * Every model is original geometry authored here, so the assets are owned by this project and carry
 * no third-party licence obligations and no brand artwork: no logos, no invented brand names and no
 * printed labels. Each model depicts the product's real packaging shape, colour and proportion as it
 * appears in the catalogue (a rice sack, a PET water bottle, a tub, a roll and so on), and the
 * product's actual name, price and stock stay in the database and are shown by the page around the
 * model.
 *
 * Run with `node scripts/build-product-models.mjs` from apps/web. The output is deterministic, so a
 * rebuild produces byte-identical files and the committed assets can be verified.
 */

import { mkdirSync, writeFileSync, statSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import * as THREE from "three";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";

// GLTFExporter reads its binary blob through FileReader, which Node does not provide.
class NodeFileReader {
  readAsArrayBuffer(blob) {
    blob.arrayBuffer().then((buffer) => {
      this.result = buffer;
      if (this.onloadend) this.onloadend();
    });
  }
  readAsDataURL(blob) {
    blob.arrayBuffer().then((buffer) => {
      this.result = `data:${blob.type};base64,${Buffer.from(buffer).toString("base64")}`;
      if (this.onloadend) this.onloadend();
    });
  }
}
globalThis.FileReader = globalThis.FileReader ?? NodeFileReader;

const here = dirname(fileURLToPath(import.meta.url));
const outDir = join(here, "..", "static", "models");
mkdirSync(outDir, { recursive: true });

// ---------- small modelling helpers ----------

const mat = (color, extra = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness: 0.78, metalness: 0, flatShading: false, ...extra });

function put(group, geometry, material, transform = {}) {
  const mesh = new THREE.Mesh(geometry, material);
  const { x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = 1, sz = 1 } = transform;
  mesh.position.set(x, y, z);
  mesh.rotation.set(rx, ry, rz);
  mesh.scale.set(sx, sy, sz);
  mesh.castShadow = false;
  mesh.receiveShadow = false;
  group.add(mesh);
  return mesh;
}

/** A rounded rectangle in the XY plane, extruded along Z: the base shape of most packaging. */
function roundedPanel(width, height, depth, radius = 0.08) {
  const w = width / 2;
  const h = height / 2;
  const r = Math.min(radius, w, h);
  const shape = new THREE.Shape();
  shape.moveTo(-w + r, -h);
  shape.lineTo(w - r, -h);
  shape.quadraticCurveTo(w, -h, w, -h + r);
  shape.lineTo(w, h - r);
  shape.quadraticCurveTo(w, h, w - r, h);
  shape.lineTo(-w + r, h);
  shape.quadraticCurveTo(-w, h, -w, h - r);
  shape.lineTo(-w, -h + r);
  shape.quadraticCurveTo(-w, -h, -w + r, -h);
  return new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: true,
    bevelSize: Math.min(0.02, depth / 4),
    bevelThickness: Math.min(0.02, depth / 4),
    bevelSegments: 2,
    curveSegments: 10,
  });
}

/** Narrows or widens an extruded panel towards its top, which turns a panel into a sack or a pouch. */
function taperTop(geometry, topScale, pivotY) {
  const position = geometry.attributes.position;
  const box = new THREE.Box3().setFromBufferAttribute(position);
  const span = Math.max(0.0001, box.max.y - box.min.y);
  for (let i = 0; i < position.count; i += 1) {
    const y = position.getY(i);
    const t = Math.min(1, Math.max(0, (y - box.min.y) / span));
    const eased = t * t * (3 - 2 * t);
    const factor = 1 + (topScale - 1) * eased;
    position.setX(i, position.getX(i) * factor);
    position.setZ(i, position.getZ(i) * factor);
    position.setY(i, y + (pivotY ?? 0));
  }
  position.needsUpdate = true;
  geometry.computeVertexNormals();
  return geometry;
}

/** A lathed profile: points are [radius, height] pairs, so bottles and cans keep their real shape. */
function lathe(points, segments = 24) {
  return new THREE.LatheGeometry(
    points.map(([radius, height]) => new THREE.Vector2(Math.max(0.0005, radius), height)),
    segments
  );
}

/** A crimped seal along the top or bottom edge of a pouch. */
function crimp(group, width, y, z, material) {
  put(group, new THREE.BoxGeometry(width, 0.045, z * 2 + 0.012), material, { y });
  for (let i = -3; i <= 3; i += 1) {
    put(group, new THREE.BoxGeometry(width * 0.82, 0.05, 0.006), material, {
      x: i * (width / 9),
      y,
      z: z + 0.008,
    });
  }
}

// ---------- the models ----------

function riceSack() {
  const g = new THREE.Group();
  const paper = mat(0xf1e7d3, { roughness: 0.92 });
  const body = taperTop(roundedPanel(0.92, 1.12, 0.44, 0.1), 0.82, 0.18);
  put(g, body, paper);
  // the folded, stitched top of a woven sack
  put(g, new THREE.BoxGeometry(0.74, 0.1, 0.34), mat(0xe4d7bd), { y: 0.72 });
  put(g, new THREE.BoxGeometry(0.78, 0.045, 0.38), mat(0xcfbf9f), { y: 0.78 });
  // a woven band across the middle, the way the store's sacks are labelled
  put(g, new THREE.BoxGeometry(0.9, 0.24, 0.46), mat(0x2f6b3f, { roughness: 0.85 }), { y: 0.06 });
  put(g, new THREE.BoxGeometry(0.5, 0.05, 0.47), mat(0xf6f1e3), { y: 0.14 });
  // side gusset seams
  for (const side of [-1, 1]) {
    put(g, new THREE.BoxGeometry(0.03, 1.0, 0.4), mat(0xdccbb0), { x: side * 0.45, y: 0.18 });
  }
  return g;
}

function beansSack() {
  const g = new THREE.Group();
  const body = taperTop(roundedPanel(0.82, 0.94, 0.4, 0.09), 0.84, 0.12);
  put(g, body, mat(0xefe3cb, { roughness: 0.92 }));
  put(g, new THREE.BoxGeometry(0.66, 0.09, 0.3), mat(0xe0d2b6), { y: 0.58 });
  put(g, new THREE.BoxGeometry(0.7, 0.04, 0.34), mat(0xc9b795), { y: 0.64 });
  put(g, new THREE.BoxGeometry(0.8, 0.2, 0.42), mat(0x7b3f2a), { y: 0.0 });
  // a window of beans, so the sack reads as beans rather than a plain bag
  put(g, new THREE.BoxGeometry(0.42, 0.16, 0.43), mat(0x4b2b18, { roughness: 0.55 }), { y: 0.0 });
  for (let i = -1; i <= 1; i += 1) {
    for (let j = -1; j <= 1; j += 1) {
      put(g, new THREE.SphereGeometry(0.03, 6, 5), mat(0x6b3f24, { roughness: 0.5 }), {
        x: i * 0.1,
        y: j * 0.06,
        z: 0.216,
        sy: 0.75,
      });
    }
  }
  return g;
}

function milkSachet() {
  const g = new THREE.Group();
  const film = mat(0xf7f9fb, { roughness: 0.5 });
  put(g, roundedPanel(0.56, 0.78, 0.07, 0.05), film);
  put(g, new THREE.BoxGeometry(0.58, 0.2, 0.08), mat(0x1f5fa9, { roughness: 0.45 }), { y: 0.04 });
  put(g, new THREE.BoxGeometry(0.4, 0.06, 0.082), mat(0xf2f6fa), { y: 0.16 });
  crimp(g, 0.6, 0.4, 0.04, mat(0xd8e2ec, { roughness: 0.4 }));
  crimp(g, 0.6, -0.4, 0.04, mat(0xd8e2ec, { roughness: 0.4 }));
  return g;
}

function waterBottle() {
  const g = new THREE.Group();
  const pet = mat(0xdff1fb, { roughness: 0.18, metalness: 0.02, transparent: true, opacity: 0.62 });
  put(
    g,
    lathe([
      [0.0, -0.5],
      [0.15, -0.5],
      [0.165, -0.46],
      [0.165, -0.12],
      [0.155, 0.02],
      [0.17, 0.06],
      [0.17, 0.3],
      [0.15, 0.38],
      [0.09, 0.44],
      [0.062, 0.47],
      [0.062, 0.5],
    ]),
    pet
  );
  // ribbed grip ring
  put(g, new THREE.TorusGeometry(0.168, 0.012, 6, 24), mat(0xcfe6f5, { roughness: 0.3 }), {
    rx: Math.PI / 2,
    y: 0.02,
  });
  put(g, new THREE.CylinderGeometry(0.066, 0.066, 0.1, 20), mat(0x2f7dc4, { roughness: 0.35 }), { y: 0.55 });
  put(g, new THREE.CylinderGeometry(0.069, 0.069, 0.03, 20), mat(0x2668a6), { y: 0.51 });
  // water line
  put(g, new THREE.CylinderGeometry(0.161, 0.161, 0.34, 20, 1, true), mat(0xbfe4f7, { roughness: 0.1, transparent: true, opacity: 0.5 }), {
    y: -0.2,
  });
  return g;
}

function yoghurtTub() {
  const g = new THREE.Group();
  put(
    g,
    lathe([
      [0.0, -0.18],
      [0.16, -0.18],
      [0.19, -0.13],
      [0.2, 0.1],
      [0.205, 0.15],
      [0.19, 0.16],
    ]),
    mat(0xe9eef3, { roughness: 0.5 })
  );
  put(g, new THREE.CylinderGeometry(0.205, 0.205, 0.012, 28), mat(0xd9dee3, { metalness: 0.55, roughness: 0.35 }), { y: 0.168 });
  put(g, new THREE.CylinderGeometry(0.212, 0.212, 0.03, 28), mat(0xeef1f4), { y: 0.148 });
  // a band of strawberry at the base, matching the fruit yoghurt
  put(g, new THREE.CylinderGeometry(0.189, 0.176, 0.19, 24), mat(0xc2354a, { roughness: 0.5 }), { y: -0.075 });
  put(g, new THREE.CylinderGeometry(0.19, 0.19, 0.02, 24), mat(0xe8552f, { roughness: 0.45 }), { y: 0.02 });
  return g;
}

function tomatoes() {
  const g = new THREE.Group();
  const skin = mat(0xcf3b2f, { roughness: 0.42 });
  const calyx = mat(0x3f7d3a, { roughness: 0.7 });
  const spots = [
    [-0.2, -0.16, 0.02, 0.19],
    [0.19, -0.2, -0.03, 0.17],
    [0.0, 0.16, 0.0, 0.18],
  ];
  for (const [x, y, z, r] of spots) {
    put(g, new THREE.SphereGeometry(r, 16, 12), skin, { x, y, z, sy: 0.86 });
    for (let i = 0; i < 5; i += 1) {
      const angle = (i / 5) * Math.PI * 2;
      put(g, new THREE.ConeGeometry(0.028, 0.11, 4), calyx, {
        x: x + Math.cos(angle) * 0.055,
        y: y + r * 0.82,
        z: z + Math.sin(angle) * 0.055,
        rx: Math.PI / 2.1,
        ry: angle,
        rz: 0,
      });
    }
    put(g, new THREE.CylinderGeometry(0.014, 0.02, 0.06, 6), calyx, { x, y: y + r * 0.9, z });
  }
  return g;
}

function onions() {
  const g = new THREE.Group();
  const skin = mat(0xb47a45, { roughness: 0.62 });
  const dry = mat(0x8d6238, { roughness: 0.9 });
  const spots = [
    [-0.2, -0.15, 0.03, 0.185],
    [0.19, -0.18, -0.02, 0.17],
    [0.0, 0.15, 0.0, 0.175],
  ];
  for (const [x, y, z, r] of spots) {
    put(
      g,
      lathe(
        [
          [0.0, -r],
          [r * 0.62, -r * 0.92],
          [r * 0.95, -r * 0.4],
          [r, 0],
          [r * 0.82, r * 0.5],
          [r * 0.42, r * 0.82],
          [r * 0.12, r * 0.95],
          [0.0, r],
        ],
        20
      ),
      skin,
      { x, y, z }
    );
    // the papery neck
    put(g, new THREE.ConeGeometry(0.03, 0.12, 6), dry, { x, y: y + r * 1.0, z });
  }
  return g;
}

function dishSoap() {
  const g = new THREE.Group();
  put(
    g,
    lathe([
      [0.0, -0.42],
      [0.13, -0.42],
      [0.155, -0.36],
      [0.16, 0.08],
      [0.15, 0.18],
      [0.1, 0.27],
      [0.07, 0.3],
      [0.07, 0.32],
    ]),
    mat(0x2f8f74, { roughness: 0.4 })
  );
  // the label panel is a slightly lighter band, not printed text
  put(g, new THREE.CylinderGeometry(0.162, 0.162, 0.3, 24), mat(0xe9f5ef, { roughness: 0.45 }), { y: -0.08 });
  // pump head
  put(g, new THREE.CylinderGeometry(0.075, 0.075, 0.06, 18), mat(0xf0f3f5, { roughness: 0.35 }), { y: 0.35 });
  put(g, new THREE.CylinderGeometry(0.028, 0.028, 0.12, 12), mat(0xdfe4e8), { y: 0.42 });
  put(g, new THREE.BoxGeometry(0.16, 0.045, 0.05), mat(0xdfe4e8), { x: 0.06, y: 0.47 });
  return g;
}

function toiletRoll() {
  const g = new THREE.Group();
  const paper = mat(0xf2ece0, { roughness: 0.95 });
  put(g, new THREE.CylinderGeometry(0.23, 0.23, 0.24, 28, 1, true), paper);
  put(g, new THREE.CylinderGeometry(0.075, 0.075, 0.245, 16, 1, true), mat(0xe6dcc8, { roughness: 1 }));
  // the rolled edge
  put(g, new THREE.TorusGeometry(0.23, 0.012, 6, 28), paper, { rx: Math.PI / 2, y: 0.12 });
  put(g, new THREE.TorusGeometry(0.23, 0.012, 6, 28), paper, { rx: Math.PI / 2, y: -0.12 });
  put(g, new THREE.TorusGeometry(0.075, 0.008, 6, 16), mat(0xdccfb6), { rx: Math.PI / 2, y: 0.12 });
  return g;
}

function detergentSachet() {
  const g = new THREE.Group();
  put(g, roundedPanel(0.62, 0.88, 0.1, 0.06), mat(0xf4f6f8, { roughness: 0.45 }));
  put(g, new THREE.BoxGeometry(0.64, 0.34, 0.11), mat(0x1d4f9c, { roughness: 0.4 }), { y: 0.12 });
  put(g, new THREE.BoxGeometry(0.64, 0.16, 0.112), mat(0xe8552f, { roughness: 0.4 }), { y: -0.14 });
  put(g, new THREE.BoxGeometry(0.3, 0.08, 0.114), mat(0xf4f6f8), { y: -0.14 });
  crimp(g, 0.66, 0.45, 0.055, mat(0xd7dee6, { roughness: 0.4 }));
  crimp(g, 0.66, -0.45, 0.055, mat(0xd7dee6, { roughness: 0.4 }));
  return g;
}

function breadLoaf() {
  const g = new THREE.Group();
  const crust = mat(0xc08a4e, { roughness: 0.85 });
  put(g, roundedPanel(0.92, 0.42, 0.46, 0.1), crust, { y: -0.1 });
  // the domed top
  put(g, new THREE.SphereGeometry(0.46, 24, 14), crust, { sy: 0.34, y: 0.1, sx: 1.0, sz: 0.5 });
  put(g, new THREE.BoxGeometry(0.92, 0.12, 0.46), crust, { y: -0.24 });
  // scoring across the crust
  for (const x of [-0.24, 0, 0.24]) {
    put(g, new THREE.BoxGeometry(0.05, 0.03, 0.4), mat(0xa9773f, { roughness: 0.9 }), { x, y: 0.24, rz: 0.08 });
  }
  return g;
}

function bodySpray() {
  const g = new THREE.Group();
  put(
    g,
    lathe([
      [0.0, -0.45],
      [0.1, -0.45],
      [0.11, -0.4],
      [0.11, 0.28],
      [0.095, 0.36],
      [0.06, 0.4],
      [0.055, 0.42],
    ]),
    mat(0x6c4fa8, { roughness: 0.35, metalness: 0.15 })
  );
  put(g, new THREE.CylinderGeometry(0.113, 0.113, 0.2, 24), mat(0xe8e2f4, { roughness: 0.4 }), { y: -0.08 });
  put(g, new THREE.CylinderGeometry(0.058, 0.058, 0.05, 18), mat(0xd8d2e6, { metalness: 0.4, roughness: 0.3 }), { y: 0.44 });
  put(g, new THREE.CylinderGeometry(0.085, 0.085, 0.16, 20), mat(0x2c2536, { roughness: 0.3 }), { y: 0.53 });
  return g;
}

/** The catalogue mapping. `product` must match the catalogue exactly; the tests enforce it. */
const MODELS = [
  { file: "rice-sack", product: "p1", name: "Local Rice", category: "Foodstuff", build: riceSack, accent: "#eef3e9", spin: 0.16 },
  { file: "beans-sack", product: "p4", name: "Beans (Oloyin)", category: "Foodstuff", build: beansSack, accent: "#f3ece2", spin: 0.16 },
  { file: "milk-sachet", product: "p11", name: "Peak Milk", category: "Drinks & Dairy", build: milkSachet, accent: "#e8f0f9", spin: 0.2 },
  { file: "water-bottle", product: "p12", name: "Bottled Water", category: "Drinks & Dairy", build: waterBottle, accent: "#e6f3fb", spin: 0.2 },
  { file: "yoghurt-tub", product: "p14", name: "Fresh Yoghurt", category: "Drinks & Dairy", build: yoghurtTub, accent: "#f8eef0", spin: 0.2 },
  { file: "tomatoes", product: "p15", name: "Fresh Tomatoes", category: "Fresh Produce", build: tomatoes, accent: "#fbeeea", spin: 0.14 },
  { file: "onions", product: "p16", name: "Onions", category: "Fresh Produce", build: onions, accent: "#f7f0e7", spin: 0.14 },
  { file: "dish-soap", product: "p19", name: "Dish Soap", category: "Household", build: dishSoap, accent: "#eaf5f0", spin: 0.18 },
  { file: "toilet-roll", product: "p20", name: "Toilet Rolls", category: "Household", build: toiletRoll, accent: "#f7f6f2", spin: 0.18 },
  { file: "detergent-sachet", product: "p21", name: "Detergent Powder", category: "Household", build: detergentSachet, accent: "#edf1f7", spin: 0.18 },
  { file: "bread-loaf", product: "p23", name: "Bread", category: "Bakery", build: breadLoaf, accent: "#faf1e4", spin: 0.14 },
  { file: "body-spray", product: "p28", name: "Perfumes", category: "Beauty & Personal Care", build: bodySpray, accent: "#f1edf8", spin: 0.18 },
];

function normalise(group) {
  const box = new THREE.Box3().setFromObject(group);
  const size = new THREE.Vector3();
  const centre = new THREE.Vector3();
  box.getSize(size);
  box.getCenter(centre);
  const height = Math.max(size.y, 0.0001);
  const scale = 1 / height;
  const holder = new THREE.Group();
  group.position.set(-centre.x, -centre.y, -centre.z);
  holder.add(group);
  holder.scale.setScalar(scale);
  holder.updateMatrixWorld(true);
  return holder;
}

function exportGlb(group) {
  return new Promise((resolve, reject) => {
    new GLTFExporter().parse(
      group,
      (result) => resolve(Buffer.from(result)),
      (error) => reject(error instanceof Error ? error : new Error(String(error?.message ?? error))),
      { binary: true, onlyVisible: true }
    );
  });
}

const manifest = { version: 1, generatedBy: "apps/web/scripts/build-product-models.mjs", models: [] };
for (const model of MODELS) {
  const scene = normalise(model.build());
  const glb = await exportGlb(scene);
  const file = join(outDir, `${model.file}.glb`);
  writeFileSync(file, glb);
  manifest.models.push({
    product: model.product,
    productName: model.name,
    category: model.category,
    src: `/static/models/${model.file}.glb`,
    bytes: glb.byteLength,
    accent: model.accent,
    spin: model.spin,
    licence: "Original geometry authored for this project (CC0-1.0). No third-party assets, no brand artwork.",
    source: "apps/web/scripts/build-product-models.mjs",
  });
  console.log(`${model.file.padEnd(18)} ${model.product}  ${String(glb.byteLength).padStart(6)} bytes  ${statSync(file).size === glb.byteLength ? "ok" : "MISMATCH"}`);
}

writeFileSync(join(outDir, "catalogue.json"), `${JSON.stringify(manifest, null, 2)}\n`);
const total = manifest.models.reduce((sum, m) => sum + m.bytes, 0);
console.log(`\n${manifest.models.length} models, ${total} bytes total, manifest written to static/models/catalogue.json`);

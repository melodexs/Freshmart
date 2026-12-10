/**
 * Interactive 3D products for the storefront.
 *
 * One engine serves both surfaces: the single-product viewer and the homepage shelf. It renders real
 * glTF models, lets the customer turn them through a full circle, tilt, zoom and reset, and keeps a
 * hard cap on live WebGL contexts so a catalogue page can never open dozens of renderers. Models are
 * fetched only when a viewer opens, cached with a small LRU, and every frame loop stops when its
 * surface is closed, scrolled away or the tab is hidden. Reduced motion gets a still, draggable model
 * and no idle turn; a failed load falls back to the product photograph.
 */

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import {
  applyDrag,
  clampPitch,
  clampZoom,
  fitDistance,
  idleTurn,
  wrapYaw,
  zoomFromPinch,
  zoomFromWheel,
} from "./product3d-math";

export interface Product3DItem {
  product: string;
  name: string;
  src: string;
  accent?: string;
  spin?: number;
  href?: string;
  price?: string;
  stock?: string;
  photo?: string;
}

export interface Product3DOptions extends Product3DItem {
  canAdd?: boolean;
  onAdd?: () => void;
}

const MAX_CONTEXTS = 2;
const CACHE_LIMIT = 6;

const prefersReducedMotion = (): boolean =>
  typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function webglAvailable(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(window.WebGLRenderingContext && (canvas.getContext("webgl2") || canvas.getContext("webgl")));
  } catch {
    return false;
  }
}

// ---------- model loading, shared across viewers ----------

const loader = new GLTFLoader();
const cache = new Map<string, Promise<THREE.Group>>();

function disposeScene(root: THREE.Object3D): void {
  root.traverse((node) => {
    const mesh = node as THREE.Mesh;
    if (mesh.geometry) mesh.geometry.dispose();
    const material = mesh.material as THREE.Material | THREE.Material[] | undefined;
    if (Array.isArray(material)) material.forEach((m) => m.dispose());
    else if (material) material.dispose();
  });
}

function trimCache(): void {
  while (cache.size > CACHE_LIMIT) {
    const oldest = cache.keys().next().value as string | undefined;
    if (oldest === undefined) return;
    const entry = cache.get(oldest);
    cache.delete(oldest);
    entry?.then(disposeScene).catch(() => undefined);
  }
}

function loadModel(src: string): Promise<THREE.Group> {
  const cached = cache.get(src);
  if (cached) {
    // Refresh recency for the LRU.
    cache.delete(src);
    cache.set(src, cached);
    return cached;
  }
  const pending = new Promise<THREE.Group>((resolve, reject) => {
    loader.load(
      src,
      (gltf) => resolve(gltf.scene),
      undefined,
      () => reject(new Error(`Could not load ${src}`))
    );
  });
  cache.set(src, pending);
  trimCache();
  return pending;
}

/** Each viewer gets its own copy of the shared geometry, so it can be disposed independently. */
function cloneModel(source: THREE.Group): THREE.Group {
  const copy = source.clone(true);
  copy.traverse((node) => {
    const mesh = node as THREE.Mesh;
    if (!mesh.isMesh) return;
    mesh.castShadow = false;
    mesh.receiveShadow = false;
    const material = mesh.material as THREE.Material | THREE.Material[];
    // Share the cached materials: they are immutable here, and sharing keeps the GPU cost flat.
    if (Array.isArray(material)) mesh.material = material.slice();
  });
  return copy;
}

// ---------- one stage: renderer, camera, lights, controls, frame loop ----------

interface Stage {
  canvas: HTMLCanvasElement;
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  pivot: THREE.Group;
  state: { yaw: number; pitch: number; zoom: number };
  home: { yaw: number; pitch: number; zoom: number };
  radius: number;
  spin: number;
  running: boolean;
  visible: boolean;
  frame: number | null;
  last: number;
  dispose(): void;
  reset(): void;
  start(): void;
  stop(): void;
}

const stages: Stage[] = [];

function retireOldest(): void {
  while (stages.length >= MAX_CONTEXTS) {
    const oldest = stages.shift();
    oldest?.dispose();
  }
}

function paint(stage: Stage): void {
  const { camera, state, radius } = stage;
  const distance = fitDistance(radius, camera.fov) / state.zoom;
  const cp = Math.cos(state.pitch);
  camera.position.set(
    Math.sin(state.yaw) * cp * distance,
    Math.sin(state.pitch) * distance,
    Math.cos(state.yaw) * cp * distance
  );
  camera.lookAt(0, 0, 0);
  stage.renderer.render(stage.scene, stage.camera);
}

function createStage(canvas: HTMLCanvasElement, accent: string, spin: number, reduced: boolean): Stage {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: window.devicePixelRatio < 2, alpha: true, powerPreference: "low-power" });
  renderer.setClearColor(0x000000, 0);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(34, 1, 0.05, 60);
  const pivot = new THREE.Group();
  scene.add(pivot);

  // Enough shading that white packaging still reads as a solid shape: a low ambient level, one warm
  // key light, a cool fill and a rim from behind to catch the edges.
  const hemi = new THREE.HemisphereLight(0xffffff, 0xcfc4ad, 1.05);
  scene.add(hemi);
  const key = new THREE.DirectionalLight(0xfff4e2, 2.7);
  key.position.set(2.4, 3.6, 3.2);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0xdce9ff, 0.75);
  fill.position.set(-3, 1.2, -2.4);
  scene.add(fill);
  const rim = new THREE.DirectionalLight(0xffffff, 1.15);
  rim.position.set(-1.6, 1.4, -3.4);
  scene.add(rim);
  // A soft contact shadow keeps the product grounded without a shadow map.
  const floor = new THREE.Mesh(
    new THREE.CircleGeometry(0.9, 32),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(accent || "#000000"), transparent: true, opacity: 0.16 })
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.62;
  scene.add(floor);

  const state = { yaw: -0.42, pitch: 0.16, zoom: 1 };
  const home = { ...state };
  const stage: Stage = {
    canvas,
    renderer,
    scene,
    camera,
    pivot,
    state,
    home,
    radius: 0.7,
    spin: reduced ? 0 : spin,
    running: false,
    visible: true,
    frame: null,
    last: 0,
    reset() {
      stage.state.yaw = home.yaw;
      stage.state.pitch = home.pitch;
      stage.state.zoom = home.zoom;
      paint(stage);
    },
    start() {
      if (stage.running) return;
      stage.running = true;
      stage.last = 0;
      const tick = (time: number): void => {
        if (!stage.running) return;
        const delta = stage.last ? (time - stage.last) / 1000 : 0;
        stage.last = time;
        if (stage.spin > 0 && stage.visible && !document.hidden) {
          stage.state.yaw = wrapYaw(stage.state.yaw + idleTurn(stage.spin, delta));
        }
        paint(stage);
        stage.frame = window.requestAnimationFrame(tick);
      };
      stage.frame = window.requestAnimationFrame(tick);
    },
    stop() {
      stage.running = false;
      if (stage.frame !== null) window.cancelAnimationFrame(stage.frame);
      stage.frame = null;
    },
    dispose() {
      stage.stop();
      disposeScene(stage.scene);
      stage.renderer.dispose();
      stage.renderer.forceContextLoss();
      const index = stages.indexOf(stage);
      if (index >= 0) stages.splice(index, 1);
    },
  };

  stages.push(stage);
  return stage;
}

/** Resize the drawing buffer to the element's CSS box, capped so mobile GPUs stay cool. */
function sizeStage(stage: Stage): void {
  const rect = stage.canvas.getBoundingClientRect();
  const width = Math.max(1, Math.round(rect.width));
  const height = Math.max(1, Math.round(rect.height));
  const ratio = Math.min(window.devicePixelRatio || 1, 1.75);
  stage.renderer.setPixelRatio(ratio);
  stage.renderer.setSize(width, height, false);
  stage.camera.aspect = width / height;
  stage.camera.updateProjectionMatrix();
  paint(stage);
}

function attachControls(stage: Stage): () => void {
  const canvas = stage.canvas;
  const pointers = new Map<number, { x: number; y: number }>();
  let pinchStart = 0;
  let pinchZoom = 1;
  let dragged = 0;

  const onDown = (event: PointerEvent): void => {
    canvas.setPointerCapture?.(event.pointerId);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    dragged = 0;
    if (pointers.size === 2) {
      const pair = [...pointers.values()];
      const a = pair[0];
      const b = pair[1];
      if (a && b) {
        pinchStart = Math.hypot(a.x - b.x, a.y - b.y);
        pinchZoom = stage.state.zoom;
      }
    }
    canvas.classList.add("grabbing");
  };

  const onMove = (event: PointerEvent): void => {
    const previous = pointers.get(event.pointerId);
    if (!previous) return;
    const dx = event.clientX - previous.x;
    const dy = event.clientY - previous.y;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });

    if (pointers.size >= 2) {
      const pair = [...pointers.values()];
      const a = pair[0];
      const b = pair[1];
      if (!a || !b) return;
      const distance = Math.hypot(a.x - b.x, a.y - b.y);
      stage.state.zoom = zoomFromPinch(pinchZoom, pinchStart, distance);
      paint(stage);
      return;
    }
    dragged += Math.abs(dx) + Math.abs(dy);
    if (dragged < 2) return;
    const next = applyDrag(stage.state.yaw, stage.state.pitch, dx, dy);
    stage.state.yaw = next.yaw;
    stage.state.pitch = next.pitch;
    paint(stage);
  };

  const onUp = (event: PointerEvent): void => {
    pointers.delete(event.pointerId);
    if (pointers.size < 2) pinchStart = 0;
    canvas.classList.remove("grabbing");
  };

  const onWheel = (event: WheelEvent): void => {
    event.preventDefault();
    stage.state.zoom = zoomFromWheel(stage.state.zoom, event.deltaY);
    paint(stage);
  };

  const onKey = (event: KeyboardEvent): void => {
    const step = 0.12;
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      stage.state.yaw = wrapYaw(stage.state.yaw + (event.key === "ArrowLeft" ? -step : step));
    } else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      stage.state.pitch = clampPitch(stage.state.pitch + (event.key === "ArrowUp" ? -step : step));
    } else if (event.key === "+" || event.key === "=") {
      stage.state.zoom = clampZoom(stage.state.zoom + 0.12);
    } else if (event.key === "-") {
      stage.state.zoom = clampZoom(stage.state.zoom - 0.12);
    } else if (event.key === "r" || event.key === "R") {
      stage.reset();
      return;
    } else {
      return;
    }
    event.preventDefault();
    paint(stage);
  };

  canvas.addEventListener("pointerdown", onDown);
  canvas.addEventListener("pointermove", onMove);
  canvas.addEventListener("pointerup", onUp);
  canvas.addEventListener("pointercancel", onUp);
  canvas.addEventListener("wheel", onWheel, { passive: false });
  canvas.addEventListener("keydown", onKey);

  return () => {
    canvas.removeEventListener("pointerdown", onDown);
    canvas.removeEventListener("pointermove", onMove);
    canvas.removeEventListener("pointerup", onUp);
    canvas.removeEventListener("pointercancel", onUp);
    canvas.removeEventListener("wheel", onWheel);
    canvas.removeEventListener("keydown", onKey);
  };
}

// ---------- the single-product viewer ----------

let modal: {
  root: HTMLElement;
  stage: Stage | null;
  detach: (() => void) | null;
  observer: IntersectionObserver | null;
  onVisibility: () => void;
  onKey: (event: KeyboardEvent) => void;
} | null = null;

function buildModal(): NonNullable<typeof modal> {
  const root = document.createElement("div");
  root.className = "v3d-overlay";
  root.hidden = true;
  root.innerHTML = `
    <div class="v3d-dialog" role="dialog" aria-modal="true" aria-labelledby="v3dName">
      <button type="button" class="v3d-close" aria-label="Close the 3D view">×</button>
      <div class="v3d-stage">
        <canvas class="v3d-canvas" tabindex="0" role="img" aria-label="Interactive 3D model. Drag or use the arrow keys to turn it."></canvas>
        <div class="v3d-loading" role="status">Loading the 3D model…</div>
        <div class="v3d-fallback" hidden>
          <img alt="" loading="lazy">
          <p>This product's 3D model could not be shown. You can still shop it below.</p>
        </div>
        <p class="v3d-hint">Drag to turn · pinch or scroll to zoom</p>
      </div>
      <div class="v3d-info">
        <h2 id="v3dName"></h2>
        <div class="v3d-meta"><span class="v3d-price"></span><span class="v3d-stock"></span></div>
        <div class="v3d-actions">
          <button type="button" class="btn-primary v3d-add">Add to cart</button>
          <button type="button" class="btn-ghost v3d-reset">Reset view</button>
        </div>
      </div>
    </div>`;
  document.body.append(root);
  return {
    root,
    stage: null,
    detach: null,
    observer: null,
    onVisibility: () => undefined,
    onKey: () => undefined,
  };
}

export function closeProductViewer(): void {
  if (!modal || modal.root.hidden) return;
  modal.root.hidden = true;
  document.documentElement.classList.remove("v3d-open");
  document.body.classList.remove("v3d-open");
  modal.stage?.dispose();
  modal.stage = null;
  modal.detach?.();
  modal.detach = null;
  modal.observer?.disconnect();
  modal.observer = null;
  document.removeEventListener("visibilitychange", modal.onVisibility);
  document.removeEventListener("keydown", modal.onKey);
}

export function openProductViewer(item: Product3DOptions): void {
  if (!webglAvailable()) return;
  modal = modal ?? buildModal();
  const ui = modal;
  const name = ui.root.querySelector<HTMLElement>("#v3dName");
  const price = ui.root.querySelector<HTMLElement>(".v3d-price");
  const stock = ui.root.querySelector<HTMLElement>(".v3d-stock");
  const addBtn = ui.root.querySelector<HTMLButtonElement>(".v3d-add");
  const resetBtn = ui.root.querySelector<HTMLButtonElement>(".v3d-reset");
  const canvasEl = ui.root.querySelector<HTMLCanvasElement>(".v3d-canvas");
  if (!canvasEl) return;
  // A disposed renderer loses its context for good, so every visit gets a fresh canvas. Reusing the
  // old one would leave later viewers rendering into a dead context.
  const canvas = canvasEl.cloneNode(false) as HTMLCanvasElement;
  canvasEl.replaceWith(canvas);
  const loading = ui.root.querySelector<HTMLElement>(".v3d-loading");
  const fallback = ui.root.querySelector<HTMLElement>(".v3d-fallback");
  const fallbackImg = fallback?.querySelector<HTMLImageElement>("img");
  const dialog = ui.root.querySelector<HTMLElement>(".v3d-dialog");

  if (name) name.textContent = item.name;
  if (price) price.textContent = item.price ?? "";
  if (stock) stock.textContent = item.stock ?? "In stock";
  if (addBtn) {
    addBtn.hidden = item.canAdd === false;
    addBtn.disabled = false;
    addBtn.textContent = "Add to cart";
    addBtn.onclick = () => {
      item.onAdd?.();
      addBtn.textContent = "Added to cart ✓";
      addBtn.disabled = true;
      window.setTimeout(() => {
        addBtn.textContent = "Add to cart";
        addBtn.disabled = false;
      }, 1600);
    };
  }
  if (resetBtn) resetBtn.onclick = () => ui.stage?.reset();
  if (loading) {
    loading.hidden = false;
    loading.textContent = "Loading the 3D model…";
  }
  if (fallback) fallback.hidden = true;
  if (fallbackImg) fallbackImg.src = item.photo ?? "";
  ui.root.hidden = false;
  document.documentElement.classList.add("v3d-open");
  document.body.classList.add("v3d-open");
  dialog?.focus?.();
  canvas?.focus();

  const reduced = prefersReducedMotion();
  retireOldest();
  ui.stage?.dispose();
  ui.detach?.();
  const stage = createStage(canvas, item.accent ?? "#000000", item.spin ?? 0.18, reduced);
  ui.stage = stage;
  ui.detach = attachControls(stage);
  sizeStage(stage);
  stage.start();

  const resize = new ResizeObserver(() => sizeStage(stage));
  resize.observe(canvas);

  ui.observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      stage.visible = entry.isIntersecting;
      if (entry.isIntersecting) stage.start();
      else stage.stop();
    }
  });
  ui.observer.observe(canvas);

  ui.onVisibility = () => {
    if (document.hidden) stage.stop();
    else if (stage.visible) stage.start();
  };
  document.addEventListener("visibilitychange", ui.onVisibility);

  ui.onKey = (event: KeyboardEvent) => {
    if (event.key === "Escape") closeProductViewer();
  };
  document.addEventListener("keydown", ui.onKey);

  const closeBtn = ui.root.querySelector<HTMLButtonElement>(".v3d-close");
  if (closeBtn) closeBtn.onclick = () => closeProductViewer();
  ui.root.onclick = (event) => {
    if (event.target === ui.root) closeProductViewer();
  };

  loadModel(item.src)
    .then((source) => {
      const copy = cloneModel(source);
      const box = new THREE.Box3().setFromObject(copy);
      const size = new THREE.Vector3();
      box.getCenter(new THREE.Vector3());
      box.getSize(size);
      // Frame on the largest dimension so a tall bottle and a wide sack both fill the stage.
      stage.radius = Math.max(size.x, size.y, size.z) * 0.5;
      const centre = new THREE.Vector3();
      box.getCenter(centre);
      copy.position.sub(centre);
      stage.pivot.add(copy);
      stage.reset();
      sizeStage(stage);
      if (loading) loading.hidden = true;
      stage.start();
    })
    .catch(() => {
      if (loading) loading.hidden = true;
      if (fallback) fallback.hidden = false;
      stage.stop();
    })
    .finally(() => {
      window.setTimeout(() => resize.disconnect(), 0);
    });
}

// ---------- the homepage shelf ----------

export interface ShelfHandle {
  dispose(): void;
}

export function mountShelf(container: HTMLElement, items: Product3DItem[]): ShelfHandle | null {
  if (!webglAvailable() || items.length === 0) return null;
  retireOldest();

  const canvas = document.createElement("canvas");
  canvas.className = "shelf3d-canvas";
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "A shelf of 3D grocery products. Drag or use the arrow keys to turn it.");
  container.append(canvas);

  const reduced = prefersReducedMotion();
  const stage = createStage(canvas, "#e9e2d2", 0, reduced);
  const detach = attachControls(stage);
  const loading = container.querySelector<HTMLElement>(".shelf3d-status");
  if (loading) loading.textContent = "Loading the 3D shelf…";

  let disposed = false;
  const spread = 1.05;
  // One model at a time: the first shelf item is on screen quickly and the network is never flooded.
  (async () => {
    const ready: Array<{ item: Product3DItem; model: THREE.Group }> = [];
    for (const item of items) {
      if (disposed) return;
      try {
        const source = await loadModel(item.src);
        if (disposed) return;
        ready.push({ item, model: cloneModel(source) });
      } catch {
        /* a missing model simply leaves a gap on the shelf */
      }
    }
    if (disposed || ready.length === 0) return;
    ready.forEach((entry, index) => {
      const offset = (index - (ready.length - 1) / 2) * spread;
      entry.model.position.x = offset;
      entry.model.scale.multiplyScalar(0.82);
      stage.pivot.add(entry.model);
    });
    stage.radius = Math.max(1.5, (ready.length * spread) / 2 + 0.7);
    stage.state.yaw = 0;
    stage.state.pitch = 0.1;
    stage.state.zoom = 1;
    stage.home.yaw = 0;
    stage.home.pitch = 0.1;
    stage.home.zoom = 1;
    if (loading) loading.hidden = true;
    container.classList.add("is-ready");
    stage.reset();
    if (!reduced) stage.start();
  })();

  const resize = new ResizeObserver(() => sizeStage(stage));
  resize.observe(canvas);
  sizeStage(stage);

  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      stage.visible = entry.isIntersecting;
      if (entry.isIntersecting && !reduced) stage.start();
      else stage.stop();
    }
  });
  observer.observe(canvas);

  const onVisibility = (): void => {
    if (document.hidden) stage.stop();
    else if (stage.visible && !reduced) stage.start();
  };
  document.addEventListener("visibilitychange", onVisibility);

  return {
    dispose(): void {
      disposed = true;
      observer.disconnect();
      resize.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      detach();
      stage.dispose();
      canvas.remove();
    },
  };
}

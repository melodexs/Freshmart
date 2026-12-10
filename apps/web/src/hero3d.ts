/* The homepage hero: a small, self-contained Three.js produce scene.
 *
 * Loaded only when the loader decides it is worth it (WebGL present, no save-data, motion
 * allowed or a single static frame is enough). Nothing here touches the shop: no cart, no
 * checkout, no network. If this file never loads, the hero keeps its photo fallback.
 *
 * Design notes:
 * - Everything is procedural, so there are no model or texture downloads to wait for.
 * - Low polygon counts, one shadow-casting light, and rendering stops when the hero is off
 *   screen or the tab is hidden, so an ordinary Android phone stays smooth and cool.
 * - `mode: "static"` renders one frame and stops, which is what prefers-reduced-motion gets.
 */

import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { createFrameLoop, createIntro, resizeDecision, stillFrameAllowed } from "./frame-loop";

export type HeroMode = "animate" | "static";
export type HeroQuality = "high" | "low";

interface StartOptions {
  container: HTMLElement;
  mode?: HeroMode;
  quality?: HeroQuality;
}

interface Produce {
  group: THREE.Group;
  baseY: number;
  baseRotY: number;
  spin: number;
  bob: number;
  phase: number;
}

const GOLD = 0xd9b25a;

/** Push each vertex in or out a little, so a sphere reads as fruit rather than a ball. */
function organic(geo: THREE.BufferGeometry, amount: number, freq: number): void {
  const pos = geo.getAttribute("position") as THREE.BufferAttribute;
  const v = new THREE.Vector3();
  for (let i = 0; i < pos.count; i += 1) {
    v.fromBufferAttribute(pos, i);
    const wobble =
      Math.sin(v.x * freq) * Math.sin(v.y * freq * 1.27 + 1.1) * Math.sin(v.z * freq * 0.86 + 0.4);
    v.multiplyScalar(1 + wobble * amount);
    pos.setXYZ(i, v.x, v.y, v.z);
  }
  pos.needsUpdate = true;
  geo.computeVertexNormals();
}

function skin(color: number, roughness = 0.55, clearcoat = 0.5): THREE.MeshPhysicalMaterial {
  return new THREE.MeshPhysicalMaterial({
    color,
    roughness,
    metalness: 0,
    clearcoat,
    clearcoatRoughness: 0.5,
    envMapIntensity: 0.32,
  });
}

function stem(color = 0x5a3a1c): THREE.Mesh {
  const mesh = new THREE.Mesh(
    new THREE.CylinderGeometry(0.022, 0.03, 0.16, 8),
    new THREE.MeshStandardMaterial({ color, roughness: 0.9 })
  );
  mesh.position.y = 0.42;
  return mesh;
}

function leaf(scale = 1, color = 0x3f8a63): THREE.Mesh {
  const shape = new THREE.Shape();
  shape.moveTo(0, 0);
  shape.bezierCurveTo(0.12, 0.06, 0.22, 0.16, 0.3, 0.28);
  shape.bezierCurveTo(0.18, 0.3, 0.05, 0.22, 0, 0);
  const geo = new THREE.ShapeGeometry(shape, 12);
  const mesh = new THREE.Mesh(
    geo,
    new THREE.MeshPhysicalMaterial({
      color,
      roughness: 0.5,
      side: THREE.DoubleSide,
      clearcoat: 0.3,
    })
  );
  mesh.scale.setScalar(scale);
  mesh.position.set(0.02, 0.44, 0.02);
  mesh.rotation.set(-0.5, 0.3, -0.35);
  return mesh;
}

function apple(seg: number): THREE.Group {
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.44, seg, seg * 0.7), skin(0xa81c1c, 0.4, 0.55));
  body.scale.set(1, 0.94, 1);
  organic(body.geometry, 0.035, 7);
  g.add(body, stem(), leaf(0.9));
  return g;
}

function orange(seg: number): THREE.Group {
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.4, seg, seg * 0.7), skin(0xd9630a, 0.6, 0.3));
  organic(body.geometry, 0.02, 22);
  g.add(body, stem(0x4c6b2a));
  return g;
}

function lemon(seg: number): THREE.Group {
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.34, seg, seg * 0.7), skin(0xe8b915, 0.52, 0.4));
  const pos = body.geometry.getAttribute("position") as THREE.BufferAttribute;
  const v = new THREE.Vector3();
  for (let i = 0; i < pos.count; i += 1) {
    v.fromBufferAttribute(pos, i);
    const taper = 1 - Math.abs(v.x) * 0.55;
    v.y *= taper;
    v.z *= taper;
    v.x *= 1.45;
    pos.setXYZ(i, v.x, v.y, v.z);
  }
  pos.needsUpdate = true;
  body.geometry.computeVertexNormals();
  g.add(body);
  g.rotation.z = 0.2;
  return g;
}

function tomato(seg: number): THREE.Group {
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.42, seg, seg * 0.7), skin(0xc21f14, 0.36, 0.6));
  body.scale.set(1, 0.82, 1);
  organic(body.geometry, 0.025, 9);
  const calyx = new THREE.Mesh(
    new THREE.ConeGeometry(0.16, 0.06, 5, 1, true),
    new THREE.MeshStandardMaterial({ color: 0x3f7a3a, roughness: 0.7, side: THREE.DoubleSide })
  );
  calyx.position.y = 0.33;
  calyx.rotation.x = Math.PI;
  g.add(body, calyx);
  return g;
}

function pear(seg: number): THREE.Group {
  const points: THREE.Vector2[] = [];
  for (let i = 0; i <= 12; i += 1) {
    const t = i / 12;
    const r = 0.1 + 0.34 * Math.sin(Math.PI * (0.18 + t * 0.78)) * (1 - t * 0.35);
    points.push(new THREE.Vector2(Math.max(r, 0.01), -0.42 + t * 0.92));
  }
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.LatheGeometry(points, seg), skin(0x8aa32b, 0.48, 0.45));
  g.add(body, stem(0x6b4a22));
  return g;
}

function grapes(seg: number): THREE.Group {
  const g = new THREE.Group();
  const berry = new THREE.SphereGeometry(0.13, Math.max(12, seg * 0.5), Math.max(10, seg * 0.4));
  const mat = skin(0x4d1f70, 0.32, 0.6);
  let n = 0;
  for (let row = 0; row < 4; row += 1) {
    const count = 4 - row;
    for (let i = 0; i < count; i += 1) {
      const m = new THREE.Mesh(berry, mat);
      const a = (i / Math.max(count - 1, 1) - 0.5) * 1.05;
      m.position.set(a, 0.34 - row * 0.19, Math.cos(a * 1.6) * 0.12);
      g.add(m);
      n += 1;
    }
  }
  if (n === 0) g.add(new THREE.Mesh(berry, mat));
  return g;
}

function carrot(seg: number): THREE.Group {
  const points: THREE.Vector2[] = [];
  for (let i = 0; i <= 10; i += 1) {
    const t = i / 10;
    points.push(new THREE.Vector2(0.005 + 0.15 * (1 - t) ** 1.4, -0.5 + t * 1.0));
  }
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.LatheGeometry(points, seg), skin(0xc2540c, 0.6, 0.22));
  g.add(body);
  const tops = new THREE.MeshStandardMaterial({ color: 0x3f8a63, roughness: 0.65, side: THREE.DoubleSide });
  for (let i = 0; i < 4; i += 1) {
    const blade = new THREE.Mesh(new THREE.ConeGeometry(0.035, 0.3, 5), tops);
    blade.position.set(Math.cos(i * 1.7) * 0.05, 0.62, Math.sin(i * 1.7) * 0.05);
    blade.rotation.z = Math.cos(i * 1.7) * 0.3;
    g.add(blade);
  }
  g.rotation.z = 0.35;
  return g;
}

export function start(options: StartOptions): void {
  const { container } = options;
  const mode: HeroMode = options.mode ?? "animate";
  const quality: HeroQuality = options.quality ?? "high";
  if (container.dataset.hero3dInit === "1") return;
  container.dataset.hero3dInit = "1";
  const low = quality === "low";

  const canvas = document.createElement("canvas");
  canvas.setAttribute("aria-hidden", "true");
  container.replaceChildren(canvas);
  container.classList.remove("hero3d-pending");
  // The stage class lets the stylesheet retire the photo fallback once real 3D is drawing.
  const stageEl = container.parentElement;

  let renderer: THREE.WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: !low, alpha: true, powerPreference: "high-performance" });
  } catch {
    container.replaceChildren();
    container.classList.remove("hero3d-on");
    stageEl?.classList.remove("hero3d-on");
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, low ? 1.15 : 1.6));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.98;
  renderer.shadowMap.enabled = !low;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 60);
  camera.position.set(0, 0.34, 6.45);
  camera.lookAt(0, -0.04, 0);

  const pmrem = new THREE.PMREMGenerator(renderer);
  const envScene = new RoomEnvironment();
  const envTexture = pmrem.fromScene(envScene, 0.05).texture;
  scene.environment = envTexture;
  scene.environmentIntensity = 0.32;

  const key = new THREE.DirectionalLight(0xfff4dc, 2.1);
  key.position.set(3.2, 5, 4.2);
  if (!low) {
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    key.shadow.camera.near = 1;
    key.shadow.camera.far = 16;
    key.shadow.camera.left = -3.2;
    key.shadow.camera.right = 3.2;
    key.shadow.camera.top = 3.2;
    key.shadow.camera.bottom = -3.2;
    key.shadow.radius = 4;
    key.shadow.bias = -0.0012;
  }
  const fill = new THREE.DirectionalLight(0xa8e6c6, 0.45);
  fill.position.set(-4, 2.2, -2.4);
  const rim = new THREE.PointLight(GOLD, 14, 14, 2);
  rim.position.set(-1.8, 2.6, -3.2);
  scene.add(key, fill, rim);

  const ground = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), new THREE.ShadowMaterial({ opacity: 0.26 }));
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -1.28;
  ground.receiveShadow = true;
  scene.add(ground);

  const halo = new THREE.Mesh(
    new THREE.TorusGeometry(1.78, 0.011, 6, 64),
    new THREE.MeshBasicMaterial({ color: GOLD, transparent: true, opacity: 0.22 })
  );
  halo.position.set(0, 0.1, -1.1);
  scene.add(halo);

  const seg = low ? 18 : 32;
  const stage = new THREE.Group();
  scene.add(stage);

  const builders: Array<(s: number) => THREE.Group> = [
    apple,
    orange,
    lemon,
    tomato,
    pear,
    grapes,
    carrot,
  ];
  // A shallow two-row display, like a counter: four at the back, three nearer the glass.
  const spots: Array<[number, number, number]> = [
    [-1.26, 0.42, -0.62],
    [-0.4, 0.56, -0.72],
    [0.48, 0.5, -0.66],
    [1.26, 0.38, -0.58],
    [-0.82, -0.46, 0.62],
    [0.1, -0.32, 0.72],
    [0.94, -0.5, 0.56],
  ];

  const produce: Produce[] = [];
  builders.forEach((build, i) => {
    if (low && i > 4) return;
    const spot = spots[i];
    if (!spot) return;
    const group = build(seg);
    const [x, y, z] = spot;
    group.position.set(x, y, z);
    group.rotation.set(0.08 * i, 0.6 * i, (i % 2 ? -1 : 1) * 0.06);
    group.traverse((child) => {
      if (child instanceof THREE.Mesh) {
        child.castShadow = !low;
        child.receiveShadow = false;
      }
    });
    // The nearer row reads larger, which is what gives the stage its depth.
    const scale = (i < 4 ? 0.82 : 1.06) + ((i * 7) % 5) * 0.02;
    group.scale.setScalar(scale);
    stage.add(group);
    produce.push({
      group,
      baseY: y,
      baseRotY: group.rotation.y,
      spin: 0.16 + (i % 3) * 0.07,
      bob: 0.05 + (i % 4) * 0.014,
      phase: i * 1.7,
    });
  });

  let width = 0;
  let height = 0;
  const resize = (): void => {
    const rect = container.getBoundingClientRect();
    const w = Math.max(1, Math.round(rect.width));
    const h = Math.max(1, Math.round(rect.height));
    if (w === width && h === height) return;
    width = w;
    height = h;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    // Static mode is painted by paintOnce(), so a resize must not draw a second frame here.
  };

  const pointer = { x: 0, y: 0 };
  const smooth = { x: 0, y: 0 };
  const onPointer = (event: PointerEvent): void => {
    pointer.x = (event.clientX / window.innerWidth - 0.5) * 2;
    pointer.y = (event.clientY / window.innerHeight - 0.5) * 2;
  };

  let elapsed = 0;
  let visible = true;
  let animate = mode === "animate";

  const paint = (): void => {
    stage.rotation.y = smooth.x * 0.18;
    stage.rotation.x = smooth.y * 0.1;
    halo.rotation.z = elapsed * 0.06;
    produce.forEach((item) => {
      item.group.position.y = item.baseY + Math.sin(elapsed * 0.9 + item.phase) * item.bob;
      // Time based, so the produce turns at the same speed whatever the frame rate is.
      item.group.rotation.y = item.baseRotY + elapsed * 0.42 * item.spin;
      item.group.rotation.z = Math.sin(elapsed * 0.5 + item.phase) * 0.05;
    });
    renderer.render(scene, camera);
  };

  // The entrance and the float share one scheduler: every frame advances both, then draws once.
  const intro = createIntro(900);
  const loop = createFrameLoop({
    request: (callback) => requestAnimationFrame(callback),
    cancel: (handle) => cancelAnimationFrame(handle),
    // A frame budget: the hero is decoration, so it never needs to redraw more often than this.
    frameMs: low ? 1000 / 40 : 1000 / 60,
    onFrame(deltaMs) {
      const dt = Math.min(deltaMs / 1000, 0.05);
      elapsed += dt;
      if (!intro.done) {
        const eased = intro.tick(deltaMs);
        stage.scale.setScalar(0.72 + eased * 0.28);
        stage.position.y = (1 - eased) * -0.35;
      }
      smooth.x += (pointer.x - smooth.x) * Math.min(1, dt * 3.2);
      smooth.y += (pointer.y - smooth.y) * Math.min(1, dt * 3.2);
      paint();
    },
  });

  /** Draw one frame without starting the loop; used by static mode and by resizes while paused. */
  const paintOnce = (): void => {
    if (!intro.done) {
      const eased = intro.tick(1000);
      stage.scale.setScalar(0.72 + eased * 0.28);
      stage.position.y = (1 - eased) * -0.35;
    }
    paint();
  };

  const run = (): void => {
    if (!visible || document.hidden) return;
    if (!animate) {
      paintOnce();
      return;
    }
    loop.start();
  };

  const stop = (): void => {
    loop.stop();
  };

  resize();
  stage.scale.setScalar(0.72);
  stage.position.y = -0.35;

  container.classList.add("hero3d-on");
  stageEl?.classList.add("hero3d-on");
  const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  if (finePointer && animate) window.addEventListener("pointermove", onPointer, { passive: true });

  const observer = new IntersectionObserver(
    (entries) => {
      visible = entries.some((entry) => entry.isIntersecting);
      if (visible) run();
      else stop();
    },
    { threshold: 0.05 }
  );
  observer.observe(container);

  const onVisibility = (): void => {
    if (document.hidden) stop();
    else run();
  };
  document.addEventListener("visibilitychange", onVisibility);

  const resizer = new ResizeObserver(() => {
    resize();
    // Only a still scene may draw here: a parked animated scene must stay parked, and the running
    // loop renders the new size on its next frame.
    if (resizeDecision({ animate, visible, hidden: document.hidden }) === "still") paintOnce();
  });
  resizer.observe(container);

  const freeScene = (): void => {
    scene.traverse((node) => {
      if (node instanceof THREE.Mesh) {
        node.geometry.dispose();
        for (const material of Array.isArray(node.material) ? node.material : [node.material]) {
          material.dispose();
        }
      }
    });
    scene.clear();
    envScene.traverse((node) => {
      if (node instanceof THREE.Mesh) node.geometry.dispose();
    });
    envTexture.dispose();
    pmrem.dispose();
  };

  let torn = false;
  const teardown = (lostContext: boolean): void => {
    if (torn) return;
    torn = true;
    loop.dispose();
    observer.disconnect();
    resizer.disconnect();
    document.removeEventListener("visibilitychange", onVisibility);
    window.removeEventListener("pointermove", onPointer);
    freeScene();
    if (!lostContext) renderer.forceContextLoss();
    renderer.dispose();
    container.replaceChildren();
    container.classList.remove("hero3d-on");
    container.removeAttribute("data-hero3d-init");
    stageEl?.classList.remove("hero3d-on");
  };

  const onLost = (event: Event): void => {
    event.preventDefault();
    teardown(true);
  };
  canvas.addEventListener("webglcontextlost", onLost);

  run();

  // The loader may flip motion on or off when the visitor changes their system setting.
  window.freshmartHero3d = Object.assign({}, window.freshmartHero3d, {
    start,
    setMode(next: HeroMode): void {
      animate = next === "animate";
      if (animate) {
        run();
        return;
      }
      // Stop the loop first, then draw the still frame only if someone can see it. A parked hero
      // stays parked: paintOnce() would also finish the entrance in one step, unseen.
      loop.stop();
      if (stillFrameAllowed({ animate, visible, hidden: document.hidden })) paintOnce();
    },
    dispose(): void {
      teardown(false);
    },
  });
}

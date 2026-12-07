/*
 * The repair in 3D, for the landing page's "Four steps" section. The lines of a Python file stand as
 * thin slabs in perspective. One cycle of about 12 seconds plays the four steps beside it:
 *   Reproduce  the faulty line turns red, a ring of light leaves it
 *   Locate     a scan plane passes down the file and lifts the faulty line out
 *   Repair     the line turns over and comes back as the fixed line, in green
 *   Prove      six test blocks light up green one by one
 * The step list (ol[data-steps-3d]) marks the step being played. A pause button stops it; with
 * reduced motion, or off screen, nothing runs. Without WebGL the still drawing in the frame stays.
 */
import * as THREE from "three";

const SLAB = new THREE.Color("#d8cfc0");
const SLAB_DIM = new THREE.Color("#e2dacd");
const RED = new THREE.Color("#c96b6b");
const CHAMPAGNE = new THREE.Color("#b69b72");
const GREEN = new THREE.Color("#6b8f71");
const TEST_OFF = new THREE.Color("#cfc6b6");

const CYCLE = 12; // seconds
const STEP_AT = [0, 3, 6, 9]; // where each step starts in the cycle
const BUG = 4; // the faulty line's index
const WIDTHS = [0.62, 0.8, 0.48, 0.58, 0.7, 0.56, 0.84, 0.4, 0.66, 0.52, 0.74];

const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
const ease = (x: number) => {
  const t = clamp01(x);
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
};
const seg = (t: number, a: number, b: number) => ease((t - a) / (b - a));

function webgl(): boolean {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

function mount(frame: HTMLElement) {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const steps = [...document.querySelectorAll<HTMLLIElement>("[data-steps-3d] li")];
  const pauseBtn = frame.querySelector<HTMLButtonElement>("[data-repair3d-pause]");

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  frame.prepend(renderer.domElement);
  renderer.domElement.setAttribute("aria-hidden", "true");
  // The still drawing stays until a frame has really drawn; a shader the GPU rejects hides the canvas.
  let failed = false;
  renderer.debug.onShaderError = () => {
    failed = true;
    frame.classList.remove("is-live");
    renderer.domElement.style.display = "none";
  };

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
  camera.position.set(4.8, 6.4, 10.2);
  camera.lookAt(0.1, -0.3, 0.5);

  scene.add(new THREE.HemisphereLight(0xfffaf0, 0xbfb3a0, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(3, 8, 5);
  scene.add(sun);

  // The file: one slab per line, indented like code.
  const file = new THREE.Group();
  file.position.x = 0.5;
  scene.add(file);
  const geo = new THREE.BoxGeometry(1, 0.1, 0.34);
  const slabs: THREE.Mesh<THREE.BoxGeometry, THREE.MeshStandardMaterial>[] = [];
  WIDTHS.forEach((w, i) => {
    const mat = new THREE.MeshStandardMaterial({ color: i % 3 === 2 ? SLAB_DIM : SLAB, roughness: 0.7 });
    const m = new THREE.Mesh(geo, mat);
    const width = w * 4.2;
    const indent = [0, 1, 2, 1, 2, 0, 0, 1, 1, 2, 0][i] * 0.38;
    m.scale.x = width;
    m.position.set(-2.1 + indent + width / 2, 0, -2.2 + i * 0.44);
    m.userData = { base: m.position.clone() };
    file.add(m);
    slabs.push(m);
  });
  // A thin base plate under the file, like a sheet.
  const plate = new THREE.Mesh(
    new THREE.BoxGeometry(5.2, 0.04, 5.6),
    new THREE.MeshStandardMaterial({ color: "#efe9df", roughness: 0.9 }),
  );
  plate.position.set(0.1, -0.09, 0);
  file.add(plate);

  // The scan plane for "Locate".
  const scan = new THREE.Mesh(
    new THREE.PlaneGeometry(5.2, 0.6),
    new THREE.MeshBasicMaterial({ color: CHAMPAGNE, transparent: true, opacity: 0, side: THREE.DoubleSide }),
  );
  scan.rotation.x = -Math.PI / 2;
  scan.position.y = 0.12;
  file.add(scan);

  // The ring of light for "Reproduce".
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(0.3, 0.36, 48),
    new THREE.MeshBasicMaterial({ color: RED, transparent: true, opacity: 0, side: THREE.DoubleSide }),
  );
  ring.rotation.x = -Math.PI / 2;
  file.add(ring);

  // Six tests for "Prove", in a row beside the file.
  const tests: THREE.Mesh<THREE.BoxGeometry, THREE.MeshStandardMaterial>[] = [];
  for (let k = 0; k < 6; k++) {
    const t = new THREE.Mesh(
      new THREE.BoxGeometry(0.34, 0.34, 0.34),
      new THREE.MeshStandardMaterial({ color: TEST_OFF, roughness: 0.6 }),
    );
    t.position.set(-1.9 + k * 0.62, 0.17, 3.2);
    file.add(t);
    tests.push(t);
  }

  const resize = () => {
    const r = frame.getBoundingClientRect();
    renderer.setSize(r.width, r.height, false);
    camera.aspect = r.width / Math.max(1, r.height);
    camera.updateProjectionMatrix();
  };
  resize();
  new ResizeObserver(resize).observe(frame);

  let current = -1;
  const markStep = (i: number) => {
    if (i === current) return;
    current = i;
    steps.forEach((li, k) => li.classList.toggle("is-current", k === i));
  };

  const bug = slabs[BUG];
  const draw = (t: number) => {
    // Reproduce: the line turns red, a ring spreads from it.
    const red = seg(t, 0.4, 1.2);
    const fixed = seg(t, 7.4, 8.2);
    bug.material.color.copy(SLAB).lerp(RED, red).lerp(GREEN, fixed);
    const rp = clamp01((t - 1) / 1.8);
    ring.position.set(bug.position.x, 0.08, bug.position.z);
    ring.scale.setScalar(1 + rp * 7);
    ring.material.opacity = t > 1 && t < 2.8 ? (1 - rp) * 0.8 : 0;

    // Locate: the scan plane passes down the file, then the line lifts out.
    const sp = seg(t, 3.2, 5.0);
    scan.position.z = -2.4 + sp * 4.8;
    scan.material.opacity = t > 3.1 && t < 5.2 ? 0.28 : 0;
    const lift = seg(t, 5.0, 6.0) * (1 - seg(t, 8.4, 9.2));
    const base = bug.userData.base as THREE.Vector3;
    bug.position.set(base.x + lift * 0.5, base.y + lift * 0.9, base.z);

    // Repair: the line turns over while lifted.
    bug.rotation.x = seg(t, 6.2, 8.0) * Math.PI * 2;

    // Prove: the tests light up one by one.
    tests.forEach((m, k) => {
      const on = seg(t, 9.2 + k * 0.28, 9.5 + k * 0.28);
      m.material.color.copy(TEST_OFF).lerp(GREEN, on);
      m.position.y = 0.17 + Math.sin(Math.PI * on) * 0.12;
    });

    file.rotation.y = Math.sin((t / CYCLE) * Math.PI * 2) * 0.06;
    renderer.render(scene, camera);
    markStep(STEP_AT.reduce((acc, at, i) => (t >= at ? i : acc), 0));
  };

  // Shown live only once every shader program has really linked (asked of the GPU itself, so a
  // driver that rejects a shader leaves the still drawing in place).
  const showLive = () => {
    const gl = renderer.getContext();
    const programs = renderer.info.programs ?? [];
    const linked =
      programs.length > 0 &&
      programs.every((p) => gl.getProgramParameter((p as unknown as { program: WebGLProgram }).program, gl.LINK_STATUS));
    if (failed || !linked) {
      frame.classList.remove("is-live");
      renderer.domElement.style.display = "none";
      return;
    }
    frame.classList.add("is-live");
  };

  if (reduced) {
    draw(CYCLE - 0.5); // the finished repair, still
    showLive();
    pauseBtn?.remove();
    return;
  }

  let playing = true;
  let visible = false;
  let t = 0;
  let last = performance.now();
  let raf = 0;
  const loop = (now: number) => {
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    if (playing && visible) t = (t + dt) % CYCLE;
    draw(t);
    raf = playing && visible ? requestAnimationFrame(loop) : 0;
  };
  const kick = () => {
    if (!raf && playing && visible) {
      last = performance.now();
      raf = requestAnimationFrame(loop);
    }
  };
  new IntersectionObserver(([e]) => {
    visible = e.isIntersecting;
    kick();
  }).observe(frame);
  pauseBtn?.addEventListener("click", () => {
    playing = !playing;
    pauseBtn.textContent = playing ? "Pause" : "Play";
    pauseBtn.setAttribute("aria-pressed", String(!playing));
    kick();
  });
  draw(t);
  showLive();
}

const frame = document.querySelector<HTMLElement>("[data-repair3d]");
if (frame && webgl()) mount(frame);

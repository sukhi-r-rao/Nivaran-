import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import { Html } from "@react-three/drei";
import * as THREE from "three";
import { buildGraph, label, type Graph } from "./graph";
import type { GraphState } from "./state";

const C = {
  pearl: new THREE.Color("#ece6da"),
  taupe: new THREE.Color("#d8cfc0"),
  champagne: new THREE.Color("#b69b72"),
  gold: new THREE.Color("#d9bd8c"),
  error: new THREE.Color("#c96b6b"),
  success: new THREE.Color("#6b8f71"),
  neutral: new THREE.Color("#a8a49e"),
};

const ease = (t: number) => 1 - Math.pow(1 - Math.min(Math.max(t, 0), 1), 3);
const clamp01 = (t: number) => Math.min(Math.max(t, 0), 1);

/* ---------------------------------------------------------------- shaders */

const haloVert = /* glsl */ `
  attribute float aSize;
  attribute float aAlpha;
  attribute vec3 aColor;
  uniform float uScale;
  varying vec3 vColor;
  varying float vAlpha;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    gl_Position = projectionMatrix * mv;
    gl_PointSize = aSize * uScale / -mv.z;
    vColor = aColor;
    vAlpha = aAlpha;
  }
`;
const haloFrag = /* glsl */ `
  varying vec3 vColor;
  varying float vAlpha;
  void main() {
    float r = length(gl_PointCoord - 0.5) * 2.0;
    float a = smoothstep(1.0, 0.0, r);
    a = a * a * a;
    gl_FragColor = vec4(vColor, a * vAlpha);
  }
`;

const edgeVert = /* glsl */ `
  attribute float aT;
  attribute float aPhase;
  attribute float aHot;
  attribute float aLit;
  varying float vT;
  varying float vPhase;
  varying float vHot;
  varying float vLit;
  void main() {
    vT = aT; vPhase = aPhase; vHot = aHot; vLit = aLit;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;
const edgeFrag = /* glsl */ `
  uniform float uTime;
  uniform float uIntro;
  uniform float uFault;
  uniform float uHeal;
  uniform float uRank;
  uniform vec3 uBase;
  uniform vec3 uHotC;
  uniform vec3 uGold;
  varying float vT;
  varying float vPhase;
  varying float vHot;
  varying float vLit;
  void main() {
    float x = fract(vT - uTime * 0.22 + vPhase);
    float pulse = pow(max(0.0, 1.0 - abs(x - 0.5) * 9.0), 3.0);
    float hot = vHot * uFault * (1.0 - uHeal);
    vec3 col = mix(uBase, uHotC, hot);
    col = mix(col, uGold, vHot * uHeal);
    float a = 0.26 + 0.9 * pulse * (0.35 + 0.65 * vPhase) + 0.45 * vLit * uRank + 0.5 * hot + 0.3 * vHot * uHeal;
    gl_FragColor = vec4(col, a * uIntro);
  }
`;

/* ---------------------------------------------------------------- scene */

type Props = {
  state: GraphState;
  interactive?: boolean;
  /** Shrinks the scene slightly (phones). */
  compact?: boolean;
  labels?: boolean;
  /** Moves the graph right by this fraction of the width (a lens shift; nothing is cut off). */
  shiftX?: number;
};

function Scene({ state, interactive, compact, labels = true, shiftX = 0 }: Props) {
  const graph = useMemo<Graph>(() => buildGraph({ perFile: compact ? 10 : 99 }), [compact]);
  const { nodes, edges, bug, ranked } = graph;
  const N = nodes.length;
  const group = useRef<THREE.Group>(null);
  const mesh = useRef<THREE.InstancedMesh>(null);
  const halo = useRef<THREE.Points>(null);
  const lines = useRef<THREE.LineSegments>(null);
  const scanRing = useRef<THREE.Mesh>(null);
  const healRing = useRef<THREE.Mesh>(null);
  const dots = useRef<THREE.Group>(null);
  const rankRefs = useRef<(HTMLDivElement | null)[]>([]);
  const [hover, setHover] = useState<number | null>(null);
  const pointer = useRef({ x: 0, y: 0 });
  const { camera, size, gl } = useThree();

  // Current node positions (they fly in during the intro).
  const pos = useMemo(() => new Float32Array(N * 3), [N]);

  const haloGeo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("aSize", new THREE.BufferAttribute(new Float32Array(N), 1));
    g.setAttribute("aAlpha", new THREE.BufferAttribute(new Float32Array(N), 1));
    g.setAttribute("aColor", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
    return g;
  }, [N, pos]);
  const haloMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: haloVert,
        fragmentShader: haloFrag,
        uniforms: { uScale: { value: 500 } },
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    [],
  );

  const edgeGeo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    const E = edges.length;
    const t = new Float32Array(E * 2);
    const ph = new Float32Array(E * 2);
    const hot = new Float32Array(E * 2);
    const lit = new Float32Array(E * 2);
    const rankSet = new Set(ranked);
    edges.forEach(([a, b], i) => {
      t[i * 2] = 0;
      t[i * 2 + 1] = 1;
      const p = ((i * 0.618) % 1) * 0.999;
      ph[i * 2] = ph[i * 2 + 1] = p;
      const h = a === bug || b === bug ? 1 : 0;
      hot[i * 2] = hot[i * 2 + 1] = h;
      const l = rankSet.has(a) && rankSet.has(b) ? 1 : 0;
      lit[i * 2] = lit[i * 2 + 1] = l;
    });
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(E * 6), 3));
    g.setAttribute("aT", new THREE.BufferAttribute(t, 1));
    g.setAttribute("aPhase", new THREE.BufferAttribute(ph, 1));
    g.setAttribute("aHot", new THREE.BufferAttribute(hot, 1));
    g.setAttribute("aLit", new THREE.BufferAttribute(lit, 1));
    return g;
  }, [edges, bug, ranked]);
  const edgeMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: edgeVert,
        fragmentShader: edgeFrag,
        uniforms: {
          uTime: { value: 0 },
          uIntro: { value: 0 },
          uFault: { value: 0 },
          uHeal: { value: 0 },
          uRank: { value: 0 },
          uBase: { value: C.champagne.clone() },
          uHotC: { value: C.error.clone() },
          uGold: { value: C.gold.clone() },
        },
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    [],
  );

  const nodeMat = useMemo(
    () =>
      new THREE.MeshPhysicalMaterial({
        roughness: 0.32,
        metalness: 0.05,
        clearcoat: 0.8,
        clearcoatRoughness: 0.2,
        sheen: 0.6,
        sheenColor: new THREE.Color("#fff4e0"),
      }),
    [],
  );
  const sphere = useMemo(() => new THREE.SphereGeometry(1, 32, 20), []);

  // Dust: a few hundred faint motes for depth.
  const dust = useMemo(() => {
    const M = compact ? 140 : 320;
    const a = new Float32Array(M * 3);
    for (let i = 0; i < M; i++) {
      const u = Math.random() * 2 - 1;
      const th = Math.random() * Math.PI * 2;
      const rr = 3 + Math.random() * 4.5;
      const s = Math.sqrt(1 - u * u);
      a[i * 3] = Math.cos(th) * s * rr;
      a[i * 3 + 1] = u * rr * 0.7;
      a[i * 3 + 2] = Math.sin(th) * s * rr;
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(a, 3));
    return g;
  }, [compact]);

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      pointer.current.x = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.current.y = (e.clientY / window.innerHeight) * 2 - 1;
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => window.removeEventListener("pointermove", onMove);
  }, []);

  useEffect(
    () => () => {
      haloGeo.dispose();
      haloMat.dispose();
      edgeGeo.dispose();
      edgeMat.dispose();
      nodeMat.dispose();
      sphere.dispose();
      dust.dispose();
    },
    [haloGeo, haloMat, edgeGeo, edgeMat, nodeMat, sphere, dust],
  );

  const tmp = useMemo(
    () => ({ m: new THREE.Matrix4(), q: new THREE.Quaternion(), s: new THREE.Vector3(), v: new THREE.Vector3(), c: new THREE.Color(), w: new THREE.Vector3(), look: new THREE.Vector3() }),
    [],
  );
  const rotY = useRef(0.6);

  useFrame(({ clock }, dt) => {
    const t = clock.elapsedTime;
    const s = state;
    const g = group.current;
    if (!g || !mesh.current) return;
    const persp = camera as THREE.PerspectiveCamera;
    if (shiftX) persp.setViewOffset(size.width, size.height, -shiftX * size.width, 0, size.width, size.height);
    else if (persp.view) persp.clearViewOffset();
    haloMat.uniforms.uScale.value = (size.height * gl.getPixelRatio()) / (2 * Math.tan(THREE.MathUtils.degToRad(persp.fov) / 2));

    // --- positions (intro fly-in) and node colours
    const healK = ease(s.heal);
    const faultK = s.fault * (1 - healK);
    const colors = haloGeo.getAttribute("aColor") as THREE.BufferAttribute;
    const sizes = haloGeo.getAttribute("aSize") as THREE.BufferAttribute;
    const alphas = haloGeo.getAttribute("aAlpha") as THREE.BufferAttribute;
    const scanY = THREE.MathUtils.lerp(-2.6, 2.6, s.scan);
    const scanOn = s.scan > 0.001 && s.scan < 0.999 ? 1 : 0;
    for (let i = 0; i < N; i++) {
      const nd = nodes[i];
      const k = ease((s.intro * 1.45 - nd.delay) / 1.0);
      const x = THREE.MathUtils.lerp(nd.from[0], nd.p[0], k);
      const y = THREE.MathUtils.lerp(nd.from[1], nd.p[1], k);
      const z = THREE.MathUtils.lerp(nd.from[2], nd.p[2], k);
      const bob = Math.sin(t * 0.6 + i * 1.7) * 0.025;
      pos[i * 3] = x;
      pos[i * 3 + 1] = y + bob;
      pos[i * 3 + 2] = z;

      const rankIdx = ranked.indexOf(i);
      const isBug = i === bug;
      let scale = nd.r * (0.2 + 0.8 * k);
      if (isBug) scale *= 1 + 0.55 * s.focus + 0.25 * faultK;
      if (rankIdx > 0) scale *= 1 + 0.25 * s.rank;
      tmp.v.set(x, y + bob, z);
      tmp.s.setScalar(scale);
      tmp.m.compose(tmp.v, tmp.q, tmp.s);
      mesh.current.setMatrixAt(i, tmp.m);

      tmp.c.copy(C.pearl).lerp(C.taupe, (nd.cluster % 3) * 0.18);
      if (rankIdx > 0) tmp.c.lerp(C.champagne, 0.55 * s.rank);
      if (isBug) {
        tmp.c.lerp(C.error, Math.min(1, faultK * 1.2));
        tmp.c.lerp(C.gold, healK);
      }
      if (hover === i) tmp.c.lerp(C.champagne, 0.6);
      mesh.current.setColorAt(i, tmp.c);

      // Halo: faint everywhere, strong on the bug, the suspects and near the scan plane.
      const near = scanOn * Math.max(0, 1 - Math.abs(y - scanY) / 0.35);
      let a = 0.18 * k + near * 0.75;
      let sz = nd.r * 9;
      let hc = C.champagne;
      if (rankIdx > 0) {
        a += 0.55 * s.rank;
        sz *= 1 + 0.4 * s.rank;
      }
      if (isBug) {
        const beat = 0.75 + 0.25 * Math.sin(t * 4.2);
        if (faultK > 0.01) {
          hc = C.error;
          a = Math.max(a, faultK * beat * 1.1);
          sz = nd.r * (11 + 4 * beat);
        }
        if (healK > 0.01) {
          hc = C.gold;
          a = Math.max(a, healK * 0.95);
          sz = nd.r * (12 + 3 * Math.sin(t * 1.4));
        }
      }
      if (hover === i) a = Math.max(a, 0.8);
      colors.setXYZ(i, hc.r, hc.g, hc.b);
      sizes.setX(i, sz);
      alphas.setX(i, a);
    }
    mesh.current.instanceMatrix.needsUpdate = true;
    if (mesh.current.instanceColor) mesh.current.instanceColor.needsUpdate = true;
    (haloGeo.getAttribute("position") as THREE.BufferAttribute).needsUpdate = true;
    colors.needsUpdate = sizes.needsUpdate = alphas.needsUpdate = true;
    mesh.current.computeBoundingSphere();

    // --- edges follow the nodes
    const ep = edgeGeo.getAttribute("position") as THREE.BufferAttribute;
    edges.forEach(([a, b], i) => {
      ep.setXYZ(i * 2, pos[a * 3], pos[a * 3 + 1], pos[a * 3 + 2]);
      ep.setXYZ(i * 2 + 1, pos[b * 3], pos[b * 3 + 1], pos[b * 3 + 2]);
    });
    ep.needsUpdate = true;
    const u = edgeMat.uniforms;
    u.uTime.value = t;
    u.uIntro.value = s.intro;
    u.uFault.value = s.fault;
    u.uHeal.value = healK;
    u.uRank.value = s.rank;

    // --- scan ring
    if (scanRing.current) {
      scanRing.current.position.y = scanY;
      const rad = Math.sqrt(Math.max(0.2, 7.6 - scanY * scanY * 0.9));
      scanRing.current.scale.setScalar(rad);
      (scanRing.current.material as THREE.MeshBasicMaterial).opacity = scanOn * 0.55 * Math.sin(Math.PI * s.scan);
    }

    // --- the suspect: test dots and the success ring
    const bx = pos[bug * 3];
    const by = pos[bug * 3 + 1];
    const bz = pos[bug * 3 + 2];
    if (dots.current) {
      dots.current.position.set(bx, by, bz);
      dots.current.rotation.y = t * 0.9;
      dots.current.children.forEach((child, i) => {
        const m = child as THREE.Mesh;
        const appear = clamp01(s.tests * 1.2 - i * 0.03);
        const filled = s.tests > (i + 1) / 7;
        m.scale.setScalar(0.035 * ease(appear) * (1 - 0.0 * healK));
        const mat = m.material as THREE.MeshBasicMaterial;
        if (!filled) mat.color.copy(C.neutral);
        else if (i === 2 && s.failDot > 0.5) mat.color.copy(C.error);
        else mat.color.copy(C.success);
      });
    }
    if (healRing.current) {
      healRing.current.position.set(bx, by, bz);
      healRing.current.quaternion.copy(camera.quaternion);
      const w = s.wave;
      healRing.current.scale.setScalar(0.12 + ease(w) * 1.3);
      (healRing.current.material as THREE.MeshBasicMaterial).opacity = w > 0 && w < 1 ? (1 - w) * 0.8 : 0;
    }

    // --- rank labels
    ranked.forEach((_ni, k) => {
      const el = rankRefs.current[k];
      if (!el) return;
      el.style.opacity = String(clamp01(s.rank * 1.4 - k * 0.12));
    });

    // --- rotation: idle spin + pointer parallax; turn the suspect toward the camera on focus
    rotY.current += dt * 0.08 * s.spin * (1 - s.focus);
    const bugAngle = Math.atan2(nodes[bug].p[0], nodes[bug].p[2]);
    let target = rotY.current;
    if (s.focus > 0) {
      const want = -bugAngle + 0.35;
      let d = want - rotY.current;
      d = Math.atan2(Math.sin(d), Math.cos(d));
      target = rotY.current + d * ease(s.focus);
      if (s.focus >= 0.999) rotY.current = target;
    }
    const px = interactive ? pointer.current.x : 0;
    const py = interactive ? pointer.current.y : 0;
    g.rotation.y += (target + px * 0.25 - g.rotation.y) * Math.min(1, dt * 3);
    g.rotation.x += (0.12 + py * 0.12 - g.rotation.x) * Math.min(1, dt * 3);

    // --- camera: dolly toward the suspect on focus
    tmp.w.set(bx, by, bz).applyMatrix4(g.matrixWorld);
    const f = ease(s.focus);
    const baseZ = compact ? 10.5 : 9.2;
    camera.position.x += (tmp.w.x * 0.3 * f - camera.position.x) * Math.min(1, dt * 3);
    camera.position.y += (tmp.w.y * 0.3 * f - camera.position.y) * Math.min(1, dt * 3);
    camera.position.z += (baseZ - 1.5 * f - camera.position.z) * Math.min(1, dt * 3);
    tmp.look.set(tmp.w.x * f, tmp.w.y * f, tmp.w.z * f * 0.5);
    camera.lookAt(tmp.look);
  });

  const onMove = (e: ThreeEvent<PointerEvent>) => {
    if (!interactive || e.instanceId == null) return;
    e.stopPropagation();
    if (e.instanceId !== hover) setHover(e.instanceId);
  };

  const hovered = hover != null ? nodes[hover] : null;

  return (
    <>
      <hemisphereLight args={["#fff3df", "#2a2925", 0.9]} />
      <directionalLight position={[-4, 5, 6]} intensity={2.2} color="#ffe9c8" />
      <directionalLight position={[5, -2, -4]} intensity={1.1} color="#b69b72" />
      <pointLight position={[0, 0, 0]} intensity={4} distance={6} color="#b69b72" />
      <group ref={group}>
        <instancedMesh
          ref={mesh}
          args={[sphere, nodeMat, N]}
          onPointerMove={onMove}
          onPointerOut={() => interactive && setHover(null)}
        />
        <points ref={halo} geometry={haloGeo} material={haloMat} renderOrder={2} />
        <lineSegments ref={lines} geometry={edgeGeo} material={edgeMat} renderOrder={1} />
        <points geometry={dust}>
          <pointsMaterial size={0.018} color="#b69b72" transparent opacity={0.5} depthWrite={false} sizeAttenuation />
        </points>
        <mesh ref={scanRing} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1, 0.006, 8, 160]} />
          <meshBasicMaterial color="#d9bd8c" transparent opacity={0} depthWrite={false} blending={THREE.AdditiveBlending} />
        </mesh>
        <group ref={dots}>
          {Array.from({ length: 6 }, (_, i) => {
            const a = (i / 6) * Math.PI * 2;
            return (
              <mesh key={i} position={[Math.cos(a) * 0.36, Math.sin(a * 2) * 0.05, Math.sin(a) * 0.36]}>
                <sphereGeometry args={[1, 16, 12]} />
                <meshBasicMaterial color="#a8a49e" toneMapped={false} />
              </mesh>
            );
          })}
        </group>
        <mesh ref={healRing}>
          <ringGeometry args={[0.96, 1, 96]} />
          <meshBasicMaterial color="#6b8f71" transparent opacity={0} depthWrite={false} toneMapped={false} side={THREE.DoubleSide} />
        </mesh>
        {labels &&
          ranked.map((ni, k) => (
            <Html key={ni} position={nodes[ni].p} center={false} zIndexRange={[5, 0]} style={{ pointerEvents: "none" }}>
              <div
                ref={(el) => {
                  rankRefs.current[k] = el;
                }}
                className="rank-tag"
                style={{ opacity: 0 }}
              >
                <span className="rank-n">#{k + 1}</span>
                <span>{label(nodes[ni])}</span>
                <span className="rank-s">{graph.scores[k].toFixed(2)}</span>
              </div>
            </Html>
          ))}
        {interactive && hovered && (
          <Html position={hovered.p} zIndexRange={[6, 0]} style={{ pointerEvents: "none" }}>
            <div className="node-tip">
              <div className="mono">{label(hovered)}</div>
              <div className="node-tip-file">{hovered.file}</div>
            </div>
          </Html>
        )}
      </group>
    </>
  );
}

export default function Constellation(props: Props & { className?: string; label: string }) {
  const { className, label: aria, ...rest } = props;
  const wrap = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(true);
  // Render only while on screen. A plain rectangle check on scroll and resize, because an
  // IntersectionObserver can miss the moment GSAP pins the section after a jump-scroll.
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    let raf = 0;
    const check = () => {
      raf = 0;
      const r = el.getBoundingClientRect();
      const m = 120;
      setVisible(r.bottom > -m && r.top < window.innerHeight + m && r.width > 0);
    };
    let trailing: ReturnType<typeof setTimeout> | undefined;
    const queue = () => {
      if (!raf) raf = requestAnimationFrame(check);
      // Check again once the pin has settled.
      clearTimeout(trailing);
      trailing = setTimeout(check, 160);
    };
    check();
    window.addEventListener("scroll", queue, { passive: true });
    window.addEventListener("resize", queue);
    const late = setTimeout(queue, 400);
    return () => {
      window.removeEventListener("scroll", queue);
      window.removeEventListener("resize", queue);
      clearTimeout(late);
      clearTimeout(trailing);
      if (raf) cancelAnimationFrame(raf);
    };
  }, []);
  return (
    <div ref={wrap} className={className} role="img" aria-label={aria}>
      <Canvas
        frameloop={visible ? "always" : "never"}
        dpr={[1, 1.75]}
        camera={{ fov: 35, position: [0, 0, rest.compact ? 10.5 : 9.2], near: 0.1, far: 60 }}
        gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
        style={{ pointerEvents: rest.interactive ? "auto" : "none" }}
      >
        <Scene {...rest} />
      </Canvas>
    </div>
  );
}

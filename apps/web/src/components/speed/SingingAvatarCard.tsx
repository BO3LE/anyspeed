"use client";

import { Environment, Html, OrbitControls, useGLTF } from "@react-three/drei";
import { Canvas, useFrame } from "@react-three/fiber";
import { Component, Suspense, useEffect, useMemo, useRef, useState, type ElementRef, type ReactNode } from "react";
import * as THREE from "three";
import { VISEMES } from "wawa-lipsync";
import { connectLipsync, isLipsyncBound, peekLipsync } from "@/lib/audio/lipsync";
import { formatSpeed } from "@/lib/speeds";

const VISEME_NAMES = Object.values(VISEMES) as string[];
const clamp01 = (n: number) => Math.min(1, Math.max(0, n));

class Boundary extends Component<
  { children: ReactNode; fallback: ReactNode; onError?: (error: Error) => void },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error: Error) {
    this.props.onError?.(error);
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

interface Live {
  playing: boolean;
  speed: number;
  audioEl: HTMLAudioElement | null;
}

interface Rig {
  pairs: { mesh: THREE.Mesh; index: number; name: string }[];
  blinks: { mesh: THREE.Mesh; index: number }[];
  head: THREE.Object3D | null;
  base: THREE.Euler;
}
interface Anim {
  nextBlink: number;
  blinkAt: number;
  energy: number;
  peak: number;
  rx: number;
  ry: number;
  rz: number;
}

/** One animation frame: lip-sync morphs, head sway, blinking. Lives outside React on purpose. */
function tick(rig: Rig, s: Anim, live: Live, group: THREE.Group | null, t: number, dt: number, reduce: boolean) {
  const { playing, speed, audioEl } = live;
  const lipsync = peekLipsync(); // null until a play gesture has created it
  const active = playing && lipsync !== null && isLipsyncBound(audioEl);

  let target: string = VISEMES.sil;
  let volume = 0;
  if (lipsync && active) {
    lipsync.processAudio();
    target = lipsync.viseme;
    volume = lipsync.features?.volume ?? 0;
  }

  // Mouth: active viseme → 1, all others → 0 (frame-rate independent smoothing).
  const k = 1 - Math.exp(-dt * 18);
  for (const { mesh, index, name } of rig.pairs) {
    const infl = mesh.morphTargetInfluences!;
    infl[index] = THREE.MathUtils.lerp(infl[index], name === target ? 1 : 0, k);
  }

  // Vocal energy, self-normalised so it does not depend on the analyser's scale.
  s.peak = Math.max(s.peak * 0.997, volume, 0.001);
  s.energy = THREE.MathUtils.lerp(s.energy, active ? clamp01(volume / s.peak) : 0, 1 - Math.exp(-dt * 6));

  // Head sway: tempo follows the playback speed, size follows the voice.
  const hz = 0.9 * speed;
  const amp = reduce ? 0 : 0.35 + 0.65 * s.energy;
  const tx = active ? Math.sin(t * Math.PI * 2 * hz) * 0.04 * amp : 0;
  const ty = active ? Math.sin(t * Math.PI * 2 * hz * 0.25) * 0.07 * amp : 0;
  const tz = active ? Math.sin(t * Math.PI * 2 * hz * 0.5) * 0.05 * amp : 0;
  const k2 = 1 - Math.exp(-dt * 8);
  s.rx = THREE.MathUtils.lerp(s.rx, tx, k2);
  s.ry = THREE.MathUtils.lerp(s.ry, ty, k2);
  s.rz = THREE.MathUtils.lerp(s.rz, tz, k2);
  if (rig.head) {
    rig.head.rotation.set(rig.base.x + s.rx, rig.base.y + s.ry, rig.base.z + s.rz);
  } else if (group) {
    group.rotation.set(s.rx, s.ry, s.rz);
  }

  // Blink every 3–5 s, playing or not.
  if (t >= s.nextBlink) {
    s.blinkAt = t;
    s.nextBlink = t + 3 + Math.random() * 2;
  }
  const p = (t - s.blinkAt) / 0.16;
  const blink = p >= 0 && p <= 1 ? Math.sin(Math.PI * p) : 0;
  for (const { mesh, index } of rig.blinks) mesh.morphTargetInfluences![index] = blink;
}

function Avatar({ url, live }: { url: string; live: React.RefObject<Live> }) {
  const { scene } = useGLTF(url);

  const rig = useMemo(() => {
    const pairs: { mesh: THREE.Mesh; index: number; name: string }[] = [];
    const blinks: { mesh: THREE.Mesh; index: number }[] = [];
    const found: { head: THREE.Object3D | null } = { head: null };
    scene.traverse((o) => {
      const m = o as THREE.Mesh;
      if (m.isMesh && m.morphTargetDictionary && m.morphTargetInfluences) {
        for (const name of VISEME_NAMES) {
          const index = m.morphTargetDictionary[name];
          if (index !== undefined) pairs.push({ mesh: m, index, name });
        }
        for (const name of ["eyeBlinkLeft", "eyeBlinkRight"]) {
          const index = m.morphTargetDictionary[name];
          if (index !== undefined) blinks.push({ mesh: m, index });
        }
      }
      if (!found.head && o.name === "Head") found.head = o;
    });

    // Slide the model so the head sits where the camera looks, whatever its scale/origin.
    scene.updateWorldMatrix(true, true);
    let offsetY: number;
    if (found.head) offsetY = -0.03 - found.head.getWorldPosition(new THREE.Vector3()).y;
    else offsetY = -(new THREE.Box3().setFromObject(scene).max.y - 0.13);

    const base = found.head ? found.head.rotation.clone() : new THREE.Euler();
    return { pairs, blinks, head: found.head, offsetY, base };
  }, [scene]);

  const reduceMotion = useRef(false);
  useEffect(() => {
    reduceMotion.current = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }, []);

  const state = useRef({ nextBlink: 3.5, blinkAt: -1, energy: 0, peak: 0.001, rx: 0, ry: 0, rz: 0 });
  const group = useRef<THREE.Group>(null);

  useFrame((frame, dt) =>
    tick(rig, state.current, live.current, group.current, frame.clock.elapsedTime, dt, reduceMotion.current),
  );

  return (
    <group ref={group} position={[0, rig.offsetY, 0]}>
      <primitive object={scene} />
    </group>
  );
}

function Rig() {
  const controls = useRef<ElementRef<typeof OrbitControls>>(null);
  // OrbitControls sets touch-action:none; let vertical swipes keep scrolling the page.
  useEffect(() => {
    const el = controls.current?.domElement as HTMLElement | undefined;
    if (el) el.style.touchAction = "pan-y";
  }, []);
  return (
    <OrbitControls
      ref={controls}
      target={[0, 0.08, 0]}
      enableZoom={false}
      enablePan={false}
      minPolarAngle={Math.PI / 2.3}
      maxPolarAngle={Math.PI / 1.8}
      minAzimuthAngle={-0.7}
      maxAzimuthAngle={0.7}
    />
  );
}

function Unavailable({ children }: { children: ReactNode }) {
  return (
    <div className="grid h-full place-items-center p-6 text-center text-ink-soft">
      <p>{children}</p>
    </div>
  );
}

function Stage({ modelUrl, live }: { modelUrl: string; live: React.RefObject<Live> }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <Unavailable>The singer could not be loaded.</Unavailable>;
  return (
    <Canvas camera={{ fov: 32, position: [0, 0.15, 0.75] }} dpr={[1, 2]} gl={{ alpha: true, antialias: true }}>
      <ambientLight intensity={0.5} />
      <directionalLight position={[1.5, 2, 2]} intensity={1.6} />
      <Boundary fallback={null}>
        <Suspense fallback={null}>
          <Environment preset="studio" />
        </Suspense>
      </Boundary>
      <Boundary
        fallback={null}
        onError={(e) => {
          console.warn(`Singer model failed (${modelUrl}):`, e.message);
          // Not during the canvas's own render: taking the canvas away has to wait for it to finish.
          queueMicrotask(() => setFailed(true));
        }}
      >
        <Suspense
          fallback={
            <Html center>
              <span className="whitespace-nowrap text-sm text-ink-soft">Loading the singer…</span>
            </Html>
          }
        >
          <Avatar url={modelUrl} live={live} />
        </Suspense>
      </Boundary>
      <Rig />
    </Canvas>
  );
}

export function SingingAvatarCard({
  modelUrl,
  audioEl,
  playing,
  speed,
  onTapReady,
}: {
  /** The singer's .glb (Oculus viseme morph targets), served by this site. */
  modelUrl: string;
  audioEl: HTMLAudioElement | null;
  playing: boolean;
  speed: number;
  /**
   * Hands the parent the function that attaches the lip-sync analyser to an <audio> element
   * (null when this card goes away). The parent must call it synchronously from the click that
   * starts playback, never from an effect: see lib/audio/lipsync.ts.
   */
  onTapReady?: (tap: ((el: HTMLMediaElement) => void) | null) => void;
}) {
  const live = useRef<Live>({ playing, speed, audioEl });
  useEffect(() => {
    live.current = { playing, speed, audioEl };
  }, [playing, speed, audioEl]);

  useEffect(() => {
    onTapReady?.(connectLipsync);
    return () => onTapReady?.(null);
  }, [onTapReady]);

  return (
    <section aria-label="Singing avatar" className="card p-4 md:p-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        <p className="eyebrow text-ink-soft">Singer · {formatSpeed(speed)}</p>
        <span
          role="status"
          className={`num inline-flex items-center gap-2 rounded-full border border-ink px-3 py-1 text-xs font-semibold tracking-widest ${
            playing ? "bg-lime" : "bg-mist"
          }`}
        >
          <span aria-hidden className={`size-2 rounded-full ${playing ? "animate-pulse bg-ink" : "bg-ink/30"}`} />
          {playing ? "SINGING" : "IDLE"}
        </span>
      </div>
      <div
        role="img"
        aria-label={
          playing ? "A 3D singer lip-syncing to the stretched song" : "A 3D singer, waiting for the song to play"
        }
        className="h-64 w-full overflow-hidden rounded-2xl border border-ink bg-paper sm:h-72"
      >
        <Boundary fallback={<Unavailable>3D is not available in this browser.</Unavailable>}>
          <Stage modelUrl={modelUrl} live={live} />
        </Boundary>
      </div>
    </section>
  );
}

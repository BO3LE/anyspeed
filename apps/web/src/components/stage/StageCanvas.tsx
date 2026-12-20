"use client";

/**
 * The 3D part of the Stage: one canvas holding every persona of the cast, of which one is shown.
 *
 * - The persona on stage loads first, on its own, so the first character is on screen after one model's
 *   download instead of four. The others follow at once; each is drawn once off screen when it arrives, so
 *   switching to it later only flips which one is visible: no loading, no shader compiling at that moment.
 * - Nothing is drawn unless something changes. While a performance plays (and the canvas is in view) a
 *   frame is drawn per display refresh; otherwise the canvas is still.
 * - The mouth follows `audio.currentTime` through lib/stage. No Web Audio node touches the sound.
 * - Lighting is made here (three lights and a generated room for reflections). No file is fetched for it.
 */
import { Canvas, useFrame, useLoader, useThree } from "@react-three/fiber";
import { Component, Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { NeutralToneMapping, PMREMGenerator, Vector3, WebGLRenderTarget, type Group, type Mesh } from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader, type GLTF } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { ExpressionTrack, VisemeTrack } from "@/lib/stage/contract";
import { REST_POSE, type ExpressionPreset } from "@/lib/stage/expression";
import { createPerformer, stepPerformer, type PerformerState } from "@/lib/stage/performer";
import { applyExpression, applyMouth, bindRig, type StageRig } from "@/lib/stage/rig";
import { opennessOf } from "@/lib/stage/visemes";

/** One character the canvas can show. */
export interface CastMember {
  id: string;
  /** Its .glb: shape keys `viseme_<id>` and the expression keys of lib/stage/rig.ts, bones Head and Neck. */
  modelUrl: string;
  preset: ExpressionPreset;
}

/** What must stay in view: the height the camera looks at, and half the height and width around it, metres. */
export interface Framing {
  targetY: number;
  halfHeight: number;
  halfWidth: number;
}
/** Head, shoulders and chest of a model built by assets/avatars. */
export const BUST_FRAMING: Framing = { targetY: 0.115, halfHeight: 0.3, halfWidth: 0.255 };
/** Head and shoulders. */
export const HEAD_FRAMING: Framing = { targetY: 0.165, halfHeight: 0.2, halfWidth: 0.2 };

/** What the canvas reads every frame. The page writes it from event handlers; React never re-renders for it. */
export interface StageLive {
  audio: HTMLAudioElement | null;
  playing: boolean;
  visemes: VisemeTrack | null;
  expression: ExpressionTrack | null;
  /** Whether the canvas can be seen (in view, tab in front). */
  visible: boolean;
  reducedMotion: boolean;
  /** Where the pointer is over the stage, -1..1 each way; the persona turns a little towards it. */
  look: [number, number];
  /** Set when a persona was asked for, to time how long the switch takes. */
  pendingSwitch: { to: string; at: number } | null;
  /** Asks the canvas for one new frame. The canvas provides it once it exists. */
  redraw: (() => void) | null;
  /** Written by the canvas each frame it draws, for measuring: frames so far, the audio time drawn, how open the mouth is. */
  stats: { frames: number; time: number; mouthOpen: number };
}

export function createStageLive(): StageLive {
  return { audio: null, playing: false, visemes: null, expression: null, visible: true, reducedMotion: false, look: [0, 0], pendingSwitch: null, redraw: null, stats: { frames: 0, time: 0, mouthOpen: 0 } };
}

const FOV = 26;
const ENTER_MS = 340;
/** Height of the Head bone in a model built by assets/avatars; other models are moved to match. */
const HEAD_BONE_Y = 0.125;
const REST_MOUTH = new Float32Array(15);

class Boundary extends Component<{ children: ReactNode; onError: (error: Error) => void }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error: Error) {
    this.props.onError(error);
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

/** Keeps the character framed whatever the shape of the canvas. */
function Camera({ framing }: { framing: Framing }) {
  const camera = useThree((three) => three.camera);
  const size = useThree((three) => three.size);
  const invalidate = useThree((three) => three.invalidate);
  useLayoutEffect(() => {
    const aspect = size.width / Math.max(1, size.height);
    const distance = Math.max(framing.halfHeight, framing.halfWidth / aspect) / Math.tan((FOV * Math.PI) / 360);
    camera.position.set(0, framing.targetY + 0.03, distance);
    camera.lookAt(0, framing.targetY, 0);
    camera.updateProjectionMatrix();
    invalidate();
  }, [camera, size, framing, invalidate]);
  return null;
}

/** Soft reflections from a room built in code. */
function StudioReflections() {
  const gl = useThree((three) => three.gl);
  const map = useMemo(() => {
    const generator = new PMREMGenerator(gl);
    const room = new RoomEnvironment();
    const texture = generator.fromScene(room, 0.04).texture;
    room.dispose();
    generator.dispose();
    return texture;
  }, [gl]);
  useEffect(() => () => map.dispose(), [map]);
  return <primitive object={map} attach="environment" />;
}

function Lights({ glow }: { glow: string }) {
  return (
    <>
      <hemisphereLight args={["#ffffff", "#2a2b36", 0.55]} />
      <directionalLight position={[0.9, 1.3, 2.2]} intensity={2.3} color="#fff3e2" />
      <directionalLight position={[-2.2, 0.4, 1.2]} intensity={0.8} color="#dbe6ff" />
      <directionalLight position={[-0.7, 1.2, -2.4]} intensity={2.8} color={glow} />
      <directionalLight position={[1.7, 0.3, -1.6]} intensity={1.3} color={glow} />
    </>
  );
}

interface CastProps {
  /** Every character. The active one is loaded first, the others right after. Keep the array's identity stable between renders. */
  cast: readonly CastMember[];
  activeId: string;
  liveRef: RefObject<StageLive>;
  onReady: () => void;
  /** Milliseconds from the request (StageLive.pendingSwitch) to the new character being on screen. */
  onSwitched?: (milliseconds: number) => void;
}

/**
 * The cast's models: the one on stage when the canvas opened comes first and alone (this is the only part
 * that suspends); the others are fetched once it has arrived and appear in the list as they do. An entry
 * is null until its model is there.
 */
function useCastModels(urls: readonly string[], activeUrl: string): { models: (GLTF | null)[]; failed: ReadonlySet<string> } {
  const [firstUrl] = useState(activeUrl);
  const first = useLoader(GLTFLoader, firstUrl);
  const [rest, setRest] = useState<ReadonlyMap<string, GLTF>>(() => new Map());
  const [failed, setFailed] = useState<ReadonlySet<string>>(() => new Set());
  useEffect(() => {
    let cancelled = false;
    const loader = new GLTFLoader();
    for (const url of urls) {
      if (url === firstUrl) continue;
      loader.loadAsync(url).then(
        (model) => {
          if (!cancelled) setRest((before) => new Map(before).set(url, model));
        },
        (problem) => {
          console.warn(`Stage: ${url} could not be loaded:`, problem);
          if (!cancelled) setFailed((before) => new Set(before).add(url));
        },
      );
    }
    return () => {
      cancelled = true;
    };
  }, [urls, firstUrl]);
  const models = useMemo(() => urls.map((url) => (url === firstUrl ? first : (rest.get(url) ?? null))), [urls, firstUrl, first, rest]);
  return { models, failed };
}

/** One rig per model, made once: a rig that changed identity would make its persona step in again. */
const RIGS = new WeakMap<object, StageRig>();
function rigOf(model: GLTF): StageRig {
  let rig = RIGS.get(model.scene);
  if (!rig) {
    rig = bindRig(model.scene);
    RIGS.set(model.scene, rig);
  }
  return rig;
}

function Cast({ cast, activeId, liveRef, onReady, onSwitched }: CastProps) {
  const urls = useMemo(() => cast.map((member) => member.modelUrl), [cast]);
  const activeIndex = Math.max(0, cast.findIndex((member) => member.id === activeId));
  const { models, failed } = useCastModels(urls, urls[activeIndex]);
  // A persona whose model cannot be had is a stage without a character: say so through the boundary.
  if (failed.has(urls[activeIndex])) throw new Error(`the model of ${cast[activeIndex].id} could not be loaded`);
  const rigs: (StageRig | null)[] = useMemo(() => models.map((model) => (model ? rigOf(model) : null)), [models]);
  const activeRig = rigs[activeIndex];
  const idleSmile = cast[activeIndex].preset.idle_smile;
  const performerRef = useRef<PerformerState>(null);
  const gl = useThree((three) => three.gl);
  const scene = useThree((three) => three.scene);
  const camera = useThree((three) => three.camera);
  const invalidate = useThree((three) => three.invalidate);
  const turntable = useRef<Group>(null);
  const entered = useRef<number | null>(null);
  const prepared = useRef(new WeakSet<StageRig>());
  const announced = useRef(false);

  // As each model arrives: put its persona in the resting pose and draw it once off screen, so that its
  // geometry and shaders are already on the graphics card when it is first shown.
  useLayoutEffect(() => {
    let fresh = false;
    rigs.forEach((rig, i) => {
      if (!rig || prepared.current.has(rig)) return;
      prepared.current.add(rig);
      fresh = true;
      applyMouth(rig, REST_MOUTH);
      applyExpression(rig, REST_POSE, 0, cast[i].preset.idle_smile);
      if (rig.missing.length > 0) console.warn(`Stage: ${cast[i].id} lacks ${rig.missing.join(", ")}`);
      // A model from elsewhere may stand on the floor: bring its Head bone to where ours is.
      if (rig.head) {
        rig.root.updateWorldMatrix(true, true);
        const head = rig.root.worldToLocal(rig.head.getWorldPosition(new Vector3()));
        rig.root.position.y = HEAD_BONE_Y - head.y * rig.root.scale.y;
      }
      rig.root.traverse((object) => {
        if ((object as Mesh).isMesh) object.frustumCulled = false;
      });
    });
    if (!fresh) return;
    const groups = models.flatMap((model) => (model ? [model.scene] : []));
    const shown = groups.map((group) => group.visible);
    groups.forEach((group) => {
      group.visible = true;
    });
    const offscreen = new WebGLRenderTarget(16, 16);
    gl.setRenderTarget(offscreen);
    gl.render(scene, camera);
    gl.setRenderTarget(null);
    offscreen.dispose();
    groups.forEach((group, i) => {
      group.visible = shown[i];
    });
    if (!announced.current) {
      announced.current = true;
      onReady();
    }
    invalidate();
    // The pose and warm-up belong to the models, not to which persona is active.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [models, rigs]);

  // A new persona steps in: the one that leaves goes back to rest, the performer starts afresh.
  useEffect(() => {
    if (!activeRig) return;
    entered.current = performance.now();
    performerRef.current = createPerformer();
    invalidate();
    return () => {
      applyMouth(activeRig, REST_MOUTH);
      applyExpression(activeRig, REST_POSE, 0, idleSmile);
    };
  }, [activeRig, idleSmile, invalidate]);

  useFrame((three) => {
    const state = liveRef.current;
    const performer = (performerRef.current ??= createPerformer());
    const now = performance.now();
    const { preset } = cast[activeIndex];
    const frame = stepPerformer(performer, {
      now,
      mediaTime: state.audio?.currentTime ?? 0,
      rate: state.audio?.playbackRate ?? 1,
      playing: state.playing,
      visemes: state.visemes,
      expression: state.expression,
      preset,
      seed: activeIndex + 1,
      reducedMotion: state.reducedMotion,
    });
    if (activeRig) {
      applyMouth(activeRig, frame.mouth);
      applyExpression(activeRig, frame.pose, frame.blink, frame.smile);
    }
    state.stats.frames += 1;
    state.stats.time = frame.time;
    state.stats.mouthOpen = opennessOf(frame.mouth);

    // Stepping in: a short turn and rise. Looking around: the whole cast turns a little towards the pointer.
    const table = turntable.current;
    let moving = false;
    if (table) {
      const since = entered.current === null ? ENTER_MS : now - entered.current;
      const progress = state.reducedMotion ? 1 : Math.min(1, since / ENTER_MS);
      const eased = 1 - (1 - progress) ** 3;
      const [lookX, lookY] = state.reducedMotion ? [0, 0] : state.look;
      const wantY = lookX * 0.32 + (1 - eased) * 0.4;
      const wantX = lookY * 0.07;
      const follow = state.reducedMotion ? 1 : 0.14;
      table.rotation.y += (wantY - table.rotation.y) * (progress < 1 ? 1 : follow);
      table.rotation.x += (wantX - table.rotation.x) * follow;
      table.scale.setScalar(0.965 + 0.035 * eased);
      table.position.y = -0.012 * (1 - eased);
      moving = progress < 1 || Math.abs(wantY - table.rotation.y) > 0.0008 || Math.abs(wantX - table.rotation.x) > 0.0008;
    }

    const pending = state.pendingSwitch;
    // A persona whose model is still on its way is not on screen yet: the switch stays pending until it is.
    if (pending && pending.to === activeId && activeRig) {
      state.pendingSwitch = null;
      // This frame draws the new persona; the next animation frame is the first moment it is on screen.
      requestAnimationFrame(() => onSwitched?.(performance.now() - pending.at));
    }
    if (state.visible && (!frame.settled || moving)) three.invalidate();
  });

  return (
    <group ref={turntable}>
      {models.map((model, i) => model && <primitive key={cast[i].id} object={model.scene} visible={i === activeIndex} />)}
    </group>
  );
}

export interface StageCanvasProps extends CastProps {
  /** The colour of the lights behind the character. */
  glow: string;
  framing?: Framing;
  onError: (error: Error) => void;
}

/** Lets the page ask for a frame (after pause, a seek, a pointer move) without loading three.js itself. */
function Redraw({ liveRef }: { liveRef: RefObject<StageLive> }) {
  const invalidate = useThree((three) => three.invalidate);
  useEffect(() => {
    const state = liveRef.current;
    state.redraw = () => invalidate();
    return () => {
      state.redraw = null;
    };
  }, [liveRef, invalidate]);
  return null;
}

export default function StageCanvas({ glow, framing = BUST_FRAMING, onError, ...cast }: StageCanvasProps) {
  return (
    <Boundary onError={onError}>
      <Canvas
        frameloop="demand"
        dpr={[1, 2]}
        camera={{ fov: FOV, near: 0.1, far: 20, position: [0, framing.targetY, 1.3] }}
        gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
        onCreated={({ gl }) => {
          gl.toneMapping = NeutralToneMapping;
        }}
        style={{ touchAction: "pan-y" }}
      >
        <Camera framing={framing} />
        <Redraw liveRef={cast.liveRef} />
        <Lights glow={glow} />
        <StudioReflections />
        <Suspense fallback={null}>
          <Cast {...cast} />
        </Suspense>
      </Canvas>
    </Boundary>
  );
}

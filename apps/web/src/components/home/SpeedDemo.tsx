"use client";

import Link from "next/link";
import { useState } from "react";
import { formatSpeed } from "@/lib/speeds";
import { SpeedPitchDial } from "../speed/SpeedPitchDial";
import { EngineLabel } from "../ui/EngineGlyph";
import { ArrowIcon } from "../ui/Icons";

/**
 * Deterministic pseudo-random number in [0, 1) from integer hashing, so the
 * sketch is bit-identical on the server and in every browser (no hydration drift).
 */
function noise(i: number, salt: number): number {
  let h = Math.imul(i + 1, 0x9e3779b1) ^ Math.imul(salt, 0x85ebca6b);
  h ^= h >>> 15;
  h = Math.imul(h, 0x2c1b3c6d);
  h ^= h >>> 12;
  h = Math.imul(h, 0x297a2d39);
  h ^= h >>> 15;
  return (h >>> 0) / 4294967296;
}

const HASHES = Array.from({ length: 30 }, (_, i) => ({
  t: 0.4 + noise(i, 1) * 9.2,
  fragility: noise(i, 2),
  drift: noise(i, 3) * 2 - 1,
}));
const SEGMENTS = Array.from({ length: 16 }, (_, i) => ({ t: 0.5 + i * 0.6, jitter: (noise(i, 4) - 0.5) * 0.5 }));

const PX = { left: 30, right: 212, top: 12, bottom: 132 };
const r2 = (v: number) => Math.round(v * 100) / 100;
const sx = (t: number) => r2(PX.left + (t / 10) * (PX.right - PX.left));
const sy = (v: number) => r2(PX.bottom - (Math.min(20, Math.max(0, v)) / 20) * (PX.bottom - PX.top));

/**
 * How much of Classic's alignment is left at a given speed. A sketch of the
 * mechanism (Δt hashes stop matching within a few percent), not a measurement.
 */
function alignment(speed: number): number {
  const x = Math.log2(speed) / 0.035;
  return Math.round(Math.exp(-x * x) * 1000) / 1000;
}

function Frame({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <svg viewBox="0 0 222 158" className="w-full" role="img" aria-label={label}>
      <line x1={PX.left} y1={PX.bottom} x2={PX.right} y2={PX.bottom} stroke="#191A23" strokeWidth="1.2" />
      <line x1={PX.left} y1={PX.bottom} x2={PX.left} y2={PX.top} stroke="#191A23" strokeWidth="1.2" />
      <text x={(PX.left + PX.right) / 2} y="150" textAnchor="middle" fontSize="10" fill="#4B4C57">
        time in the clip →
      </text>
      <text transform={`translate(14 ${(PX.top + PX.bottom) / 2}) rotate(-90)`} textAnchor="middle" fontSize="10" fill="#4B4C57">
        time in the song →
      </text>
      {/* where matches fall at 1× */}
      <line x1={sx(0)} y1={sy(0)} x2={sx(10)} y2={sy(10)} stroke="#191A23" strokeWidth="1.2" strokeDasharray="5 4" opacity="0.55" />
      {children}
    </svg>
  );
}

const NO_OP = () => {};

/**
 * The idea in one interaction: move the dial and watch Classic's diagonal fall
 * apart while PeakNetFP's line only tilts.
 *
 * Speed only, on purpose. This is a drawing, so it shows the one mechanism that
 * needs no numbers. What a pitch shift does to each engine is measured, and
 * belongs on the Evaluation page with its figures, not here as a sketch.
 */
export function SpeedDemo() {
  const [speed, setSpeed] = useState(1);
  const left = alignment(speed);
  const classicHolds = left > 0.5;

  return (
    <div className="card p-5 md:p-7">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-xl font-semibold">Turn the dial</p>
        <p className="eyebrow rounded-full border border-ink/40 px-2.5 py-1 text-ink-soft">sketch of the idea · not live data</p>
      </div>
      <SpeedPitchDial
        speed={speed}
        pitchSt={0}
        linked={false}
        onSpeedChange={setSpeed}
        onPitchChange={NO_OP}
        onLinkedChange={NO_OP}
        showPitch={false}
        spinning
        className="mt-2"
      />

      <div className="mt-5 grid grid-cols-2 gap-3">
        <div className="rounded-2xl border border-ink bg-classic-wash p-3">
          <p className="mb-1 text-sm font-semibold sm:text-base">
            <EngineLabel engine="classic" size={14} />
          </p>
          <Frame label={`Sketch: at ${formatSpeed(speed)} Classic's matching hashes ${classicHolds ? "sit on the diagonal" : "have scattered off the diagonal"}.`}>
            {HASHES.map((h, i) => {
              const alive = h.fragility < left;
              const y = speed * h.t + h.drift * (1 - left) * 7;
              return alive ? (
                <circle key={i} cx={sx(h.t)} cy={sy(y)} r="3.2" fill="#F0418C" />
              ) : (
                <circle key={i} cx={sx(h.t)} cy={sy(y)} r="2.6" fill="none" stroke="#191A23" strokeOpacity="0.35" strokeWidth="1" />
              );
            })}
          </Frame>
          <p className="mt-1 text-sm font-medium" aria-live="polite">
            {classicHolds ? "Lines up — match" : "Falls apart — no match"}
          </p>
        </div>

        <div className="rounded-2xl border border-ink bg-peaknet-wash p-3">
          <p className="mb-1 text-sm font-semibold sm:text-base">
            <EngineLabel engine="peaknet" size={14} />
          </p>
          <Frame label={`Sketch: at ${formatSpeed(speed)} PeakNetFP's segment matches fall on a line of slope ${speed.toFixed(2)}.`}>
            <line x1={sx(0)} y1={sy(0)} x2={sx(10)} y2={sy(10 * speed)} stroke="#191A23" strokeWidth="2" strokeLinecap="round" />
            {SEGMENTS.map((s, i) => {
              const cx = sx(s.t);
              const cy = sy(speed * s.t + s.jitter);
              return <path key={i} d={`M${cx} ${cy - 4.4} L${cx + 4.2} ${cy + 3.2} H${cx - 4.2} Z`} fill="#2FA8C4" />;
            })}
          </Frame>
          <p className="mt-1 text-sm font-medium">
            Tilts — slope <span className="num">{speed.toFixed(2)}</span> = speed
          </p>
        </div>
      </div>

      <p className="mt-4 text-sm text-ink-soft">
        The dashed line is where matches fall at original speed.{" "}
        <Link href="/speed-lab" className="link inline-flex items-center gap-1 text-ink">
          Try it on real audio <ArrowIcon size={14} />
        </Link>
      </p>
    </div>
  );
}

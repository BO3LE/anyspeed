"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  clampSpeed,
  describePitch,
  describeSpeed,
  formatPitch,
  formatPitchTick,
  formatSpeed,
  formatSpeedTick,
  LINKED_MAX_SPEED,
  LINKED_MIN_SPEED,
  MAX_PITCH,
  MAX_SPEED,
  MIN_PITCH,
  MIN_SPEED,
  PAPER_SPEEDS,
  PITCH_PRESETS,
  pitchToUnit,
  roundSpeed,
  speedToUnit,
  unitToPitch,
  unitToSpeed,
} from "@/lib/speeds";

// Geometry (viewBox units). The pitch arc nests inside the speed arc; the record sits at the base of the pitch arc.
const W = 380;
const H = 290;
const CX = 190;
const CY = 240;
const R_SPEED = 172;
const R_PITCH = 96;
const SPEED_LABELLED = [0.5, 0.7, 1, 1.4, 2];
const SPEED_PRESETS = [0.5, 0.7, 0.9, 1, 1.1, 1.4, 2];
const PITCH_LABELLED = [-6, -3, 0, 3, 6];
const INK = "#191A23";
const LIME = "#B9FF66";
const CYAN = "#2FA8C4";
const CYAN_TINT = "#6EC6D9";
const MONO = "var(--font-jetbrains-mono), monospace";

function polar(unit: number, radius: number): [number, number] {
  const theta = Math.PI * (1 - unit);
  // Rounded so server and browser print identical coordinates.
  return [Math.round((CX + radius * Math.cos(theta)) * 100) / 100, Math.round((CY - radius * Math.sin(theta)) * 100) / 100];
}

function arcPath(fromUnit: number, toUnit: number, radius: number): string {
  const a = Math.min(fromUnit, toUnit);
  const b = Math.max(fromUnit, toUnit);
  const [x0, y0] = polar(a, radius);
  const [x1, y1] = polar(b, radius);
  return `M${x0} ${y0} A${radius} ${radius} 0 0 1 ${x1} ${y1}`;
}

/** Eases toward `target` over ~240 ms (handle slides when a preset is pressed); follows exactly while `instant` (dragging). */
function useEased(target: number, instant: boolean): number {
  const [shown, setShown] = useState(target);
  const current = useRef(target);
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const from = current.current;
    const t0 = performance.now();
    const ms = instant || reduce ? 0 : 240;
    let raf = 0;
    const tick = (now: number) => {
      const p = ms === 0 ? 1 : Math.min(1, (now - t0) / ms);
      current.current = from + (target - from) * (1 - (1 - p) ** 3);
      setShown(current.current);
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, instant]);
  return instant ? target : shown;
}

function Handle({ x, y, r, dot, dotColor }: { x: number; y: number; r: number; dot: number; dotColor: string }) {
  return (
    <>
      <circle cx={x} cy={y + 2.5} r={r} fill={INK} opacity="0.25" />
      <circle cx={x} cy={y} r={r} fill={INK} />
      <circle cx={x} cy={y} r={dot} fill={dotColor} />
      {/* bigger invisible target for thumbs */}
      <circle cx={x} cy={y} r={r + 9} fill="transparent" />
    </>
  );
}

function Pill({ active, disabled, onClick, children }: { active: boolean; disabled: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      disabled={disabled}
      aria-pressed={active}
      onClick={onClick}
      className={`num rounded-full border border-ink px-3 py-1.5 text-sm font-medium transition-colors ${active ? "bg-ink text-paper" : "bg-paper hover:bg-lime"}`}
    >
      {children}
    </button>
  );
}

/**
 * Two nested half-circle dials. Outer: playback speed, 0.5×–2× on a log scale (1× at the top).
 * Inner: pitch shift, −6 to +6 semitones (0 at the top). The record sits under the inner arc.
 * Drag a handle, tap the arc, or use the keyboard (←/→ fine, Shift/PageUp/PageDown coarse, Home/End ends).
 * The state, including the "link pitch to speed" coupling, lives in `useSpeedPitch`.
 */
export function SpeedPitchDial({
  speed,
  pitchSt,
  linked,
  onSpeedChange,
  onPitchChange,
  onLinkedChange,
  disabled = false,
  spinning = false,
  showPresets = true,
  showPitch = true,
  className = "",
}: {
  speed: number;
  pitchSt: number;
  linked: boolean;
  onSpeedChange: (speed: number) => void;
  onPitchChange: (st: number) => void;
  onLinkedChange: (linked: boolean) => void;
  disabled?: boolean;
  spinning?: boolean;
  showPresets?: boolean;
  /** false: speed only (no pitch arc, presets or link switch), for places that only talk about speed. */
  showPitch?: boolean;
  className?: string;
}) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [dragging, setDragging] = useState<"speed" | "pitch" | null>(null);

  const shownSpeed = useEased(speed, dragging === "speed");
  const shownPitch = useEased(pitchSt, dragging === "pitch");
  const speedUnit = speedToUnit(shownSpeed);
  const pitchUnit = pitchToUnit(shownPitch);
  const [sx, sy] = polar(speedUnit, R_SPEED);
  const [px, py] = polar(pitchUnit, R_PITCH);

  const unitAt = useCallback((clientX: number, clientY: number) => {
    const svg = svgRef.current;
    if (!svg) return null;
    const rect = svg.getBoundingClientRect();
    const x = ((clientX - rect.left) / rect.width) * W;
    const y = ((clientY - rect.top) / rect.height) * H;
    let theta = Math.atan2(CY - y, x - CX);
    if (theta < 0) theta = x < CX ? Math.PI : 0;
    return 1 - theta / Math.PI;
  }, []);

  const setSpeedFromUnit = (u: number) => {
    let s = roundSpeed(unitToSpeed(u));
    if (Math.abs(s - 1) < 0.02) s = 1; // gentle detent at original speed
    onSpeedChange(Number(clampSpeed(s).toFixed(2)));
  };

  const apply = (kind: "speed" | "pitch", clientX: number, clientY: number) => {
    const u = unitAt(clientX, clientY);
    if (u === null) return;
    if (kind === "speed") setSpeedFromUnit(u);
    else onPitchChange(unitToPitch(u));
  };

  const handlers = (kind: "speed" | "pitch") =>
    disabled
      ? {}
      : {
          onPointerDown: (e: React.PointerEvent<SVGElement>) => {
            setDragging(kind);
            e.currentTarget.setPointerCapture(e.pointerId);
            apply(kind, e.clientX, e.clientY);
          },
          onPointerMove: (e: React.PointerEvent<SVGElement>) => {
            if (dragging === kind) apply(kind, e.clientX, e.clientY);
          },
          onPointerUp: () => setDragging(null),
          onPointerCancel: () => setDragging(null),
        };

  const onSpeedKey = (e: React.KeyboardEvent) => {
    if (disabled) return;
    const fine = e.shiftKey ? 0.1 : 0.01;
    let next: number;
    switch (e.key) {
      case "ArrowRight":
      case "ArrowUp":
        next = speed + fine;
        break;
      case "ArrowLeft":
      case "ArrowDown":
        next = speed - fine;
        break;
      case "PageUp":
        next = PAPER_SPEEDS.find((s) => s > speed + 1e-6) ?? MAX_SPEED;
        break;
      case "PageDown":
        next = [...PAPER_SPEEDS].reverse().find((s) => s < speed - 1e-6) ?? MIN_SPEED;
        break;
      case "Home":
        next = MIN_SPEED;
        break;
      case "End":
        next = MAX_SPEED;
        break;
      default:
        return;
    }
    e.preventDefault();
    onSpeedChange(Number(clampSpeed(roundSpeed(next)).toFixed(2)));
  };

  const onPitchKey = (e: React.KeyboardEvent) => {
    if (disabled) return;
    const step = e.shiftKey ? 3 : 1;
    let next: number;
    switch (e.key) {
      case "ArrowRight":
      case "ArrowUp":
        next = pitchSt + step;
        break;
      case "ArrowLeft":
      case "ArrowDown":
        next = pitchSt - step;
        break;
      case "PageUp":
        next = pitchSt + 3;
        break;
      case "PageDown":
        next = pitchSt - 3;
        break;
      case "Home":
        next = MIN_PITCH;
        break;
      case "End":
        next = MAX_PITCH;
        break;
      default:
        return;
    }
    e.preventDefault();
    onPitchChange(next);
  };

  const cursor = disabled ? "not-allowed" : "pointer";
  const speedFill = Math.abs(speedUnit - 0.5) > 0.004;
  const pitchFill = Math.abs(pitchUnit - 0.5) > 0.004;

  return (
    <div className={`grid justify-items-center gap-4 ${className}`}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className={`w-full max-w-[440px] select-none ${disabled ? "opacity-60" : ""}`}>
        {/* ---- Outer arc: speed ticks + labels ---- */}
        {PAPER_SPEEDS.map((s) => {
          const u = speedToUnit(s);
          const major = SPEED_LABELLED.includes(s);
          const [x0, y0] = polar(u, R_SPEED + 16);
          const [x1, y1] = polar(u, R_SPEED + (major ? 27 : 22));
          return <line key={s} x1={x0} y1={y0} x2={x1} y2={y1} stroke={INK} strokeWidth={major ? 2.2 : 1.2} strokeLinecap="round" />;
        })}
        {SPEED_LABELLED.map((s) => {
          const u = speedToUnit(s);
          const atEnd = u < 0.01 || u > 0.99;
          const [x, y] = atEnd ? [CX + (u < 0.5 ? -R_SPEED : R_SPEED), CY + 34] : polar(u, R_SPEED + 42);
          return (
            <text key={s} x={x} y={y} dy="0.35em" textAnchor="middle" fontSize="13" fontWeight="600" fill={INK} fontFamily={MONO}>
              {formatSpeedTick(s)}
            </text>
          );
        })}

        {/* ---- Outer arc: track ---- */}
        <path d={arcPath(0, 1, R_SPEED)} fill="none" stroke={INK} strokeWidth="26" strokeLinecap="round" />
        <path d={arcPath(0, 1, R_SPEED)} fill="none" stroke="#F3F3F3" strokeWidth="23.5" strokeLinecap="round" />
        {speedFill && <path d={arcPath(0.5, speedUnit, R_SPEED)} fill="none" stroke={LIME} strokeWidth="23.5" strokeLinecap="butt" />}
        <line x1={CX} y1={CY - R_SPEED - 13} x2={CX} y2={CY - R_SPEED + 13} stroke={INK} strokeWidth="2.2" />

        {/* ---- Inner arc: pitch ticks + labels ---- */}
        {showPitch && Array.from({ length: MAX_PITCH - MIN_PITCH + 1 }, (_, i) => MIN_PITCH + i).map((st) => {
          const u = pitchToUnit(st);
          const major = PITCH_LABELLED.includes(st);
          const [x0, y0] = polar(u, R_PITCH + 13);
          const [x1, y1] = polar(u, R_PITCH + (major ? 21 : 17));
          return <line key={st} x1={x0} y1={y0} x2={x1} y2={y1} stroke={INK} strokeWidth={major ? 2 : 1} strokeLinecap="round" />;
        })}
        {showPitch && PITCH_LABELLED.filter((st) => st !== 0).map((st) => {
          const u = pitchToUnit(st);
          const atEnd = u < 0.01 || u > 0.99;
          const [x, y] = atEnd ? [CX + (u < 0.5 ? -R_PITCH : R_PITCH), CY + 30] : polar(u, R_PITCH + 32);
          return (
            <text key={st} x={x} y={y} dy="0.35em" textAnchor="middle" fontSize="12" fontWeight="600" fill={INK} fontFamily={MONO}>
              {formatPitchTick(st)}
            </text>
          );
        })}

        {/* ---- Inner arc: track ---- */}
        {showPitch && (
          <>
            <path d={arcPath(0, 1, R_PITCH)} fill="none" stroke={INK} strokeWidth="22" strokeLinecap="round" />
            <path d={arcPath(0, 1, R_PITCH)} fill="none" stroke="#F3F3F3" strokeWidth="19.5" strokeLinecap="round" />
            {pitchFill && <path d={arcPath(0.5, pitchUnit, R_PITCH)} fill="none" stroke={CYAN_TINT} strokeWidth="19.5" strokeLinecap="butt" />}
            <line x1={CX} y1={CY - R_PITCH - 11} x2={CX} y2={CY - R_PITCH + 11} stroke={INK} strokeWidth="2" />
          </>
        )}

        {/* ---- Record, at the base of the pitch arc ---- */}
        <g
          style={{
            transformOrigin: `${CX}px ${CY}px`,
            animation: spinning ? `spin ${(1.8 / speed).toFixed(3)}s linear infinite` : undefined,
          }}
        >
          <circle cx={CX} cy={CY} r="32" fill={INK} />
          <circle cx={CX} cy={CY} r="26" fill="none" stroke="#FFFFFF" strokeOpacity="0.16" />
          <circle cx={CX} cy={CY} r="20" fill="none" stroke="#FFFFFF" strokeOpacity="0.16" />
          <circle cx={CX} cy={CY} r="12" fill={LIME} />
          <circle cx={CX} cy={CY - 7} r="2" fill={INK} />
          <circle cx={CX} cy={CY} r="1.8" fill={INK} />
        </g>

        {/* ---- Read-outs ---- */}
        <text x={CX} y={CY - 127} textAnchor="middle" fontSize="32" fontWeight="600" fill={INK} letterSpacing="-1">
          {formatSpeed(speed)}
        </text>
        <text x={CX} y={CY - 114} textAnchor="middle" fontSize="11" fontWeight="500" fill="#4B4C57">
          {describeSpeed(speed)}
        </text>
        {showPitch && (
          <>
            <text x={CX} y={CY - 56} textAnchor="middle" fontSize="26" fontWeight="600" fill={INK} letterSpacing="-0.5">
              {formatPitch(pitchSt)}
            </text>
            <text x={CX} y={CY - 43} textAnchor="middle" fontSize="11" fontWeight="500" fill="#4B4C57">
              {describePitch(pitchSt)}
            </text>
          </>
        )}

        {/* ---- Touch targets (only these capture touches, so the page still scrolls elsewhere) ---- */}
        <path d={arcPath(0, 1, R_SPEED)} fill="none" stroke="transparent" strokeWidth="58" strokeLinecap="round" style={{ touchAction: "none", cursor }} {...handlers("speed")} />
        {showPitch && (
          <path d={arcPath(0, 1, R_PITCH)} fill="none" stroke="transparent" strokeWidth="40" strokeLinecap="round" style={{ touchAction: "none", cursor }} {...handlers("pitch")} />
        )}

        {/* ---- Handles ---- */}
        <g
          role="slider"
          tabIndex={disabled ? -1 : 0}
          aria-label="Playback speed"
          aria-valuemin={linked ? Number(LINKED_MIN_SPEED.toFixed(2)) : MIN_SPEED}
          aria-valuemax={linked ? Number(LINKED_MAX_SPEED.toFixed(2)) : MAX_SPEED}
          aria-valuenow={speed}
          aria-valuetext={`${formatSpeed(speed)}, ${describeSpeed(speed)}`}
          aria-disabled={disabled}
          aria-orientation="horizontal"
          onKeyDown={onSpeedKey}
          style={{ touchAction: "none", cursor: disabled ? "not-allowed" : "grab", outlineOffset: 4 }}
          {...handlers("speed")}
        >
          <Handle x={sx} y={sy} r={14} dot={5} dotColor={LIME} />
        </g>
        {showPitch && (
        <g
          role="slider"
          tabIndex={disabled ? -1 : 0}
          aria-label="Pitch shift in semitones"
          aria-valuemin={MIN_PITCH}
          aria-valuemax={MAX_PITCH}
          aria-valuenow={pitchSt}
          aria-valuetext={`${formatPitch(pitchSt)}, ${describePitch(pitchSt)}`}
          aria-disabled={disabled}
          aria-orientation="horizontal"
          onKeyDown={onPitchKey}
          style={{ touchAction: "none", cursor: disabled ? "not-allowed" : "grab", outlineOffset: 4 }}
          {...handlers("pitch")}
        >
          <Handle x={px} y={py} r={11} dot={4} dotColor={CYAN} />
        </g>
        )}
      </svg>

      {showPresets && (
        <div className="grid w-full max-w-[440px] gap-3">
          <div role="group" aria-label="Speed presets" className="flex flex-wrap items-center justify-center gap-1.5">
            <span className="eyebrow w-full text-center text-ink-soft sm:w-auto sm:pr-1">Speed</span>
            {SPEED_PRESETS.map((s) => (
              <Pill key={s} active={Math.abs(speed - s) < 0.005} disabled={disabled} onClick={() => onSpeedChange(s)}>
                {formatSpeedTick(s)}
              </Pill>
            ))}
          </div>
          {showPitch && (
          <>
          <div role="group" aria-label="Pitch presets" className="flex flex-wrap items-center justify-center gap-1.5">
            <span className="eyebrow w-full text-center text-ink-soft sm:w-auto sm:pr-1">Pitch</span>
            {PITCH_PRESETS.map((st) => (
              <Pill key={st} active={pitchSt === st} disabled={disabled} onClick={() => onPitchChange(st)}>
                {formatPitch(st)}
              </Pill>
            ))}
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={linked}
            disabled={disabled}
            onClick={() => onLinkedChange(!linked)}
            className={`mx-auto inline-flex items-center gap-2.5 rounded-full border border-ink px-4 py-2 text-sm font-medium transition-colors ${linked ? "bg-lime" : "bg-paper hover:bg-mist"}`}
          >
            <span aria-hidden className={`grid size-4 place-items-center rounded-[5px] border border-ink ${linked ? "bg-ink text-paper" : "bg-paper"}`}>
              {linked && (
                <svg viewBox="0 0 12 12" className="size-3" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M2.5 6.3 5 8.8l4.5-5.3" />
                </svg>
              )}
            </span>
            Link pitch to speed (resample)
          </button>
          {linked && (
            <p className="text-center text-sm text-ink-soft" role="status">
              Like a record or tape: pitch = 12·log₂(speed). The speed dial stops at {formatSpeed(LINKED_MIN_SPEED)}–{formatSpeed(LINKED_MAX_SPEED)}, where the pitch dial ends.
            </p>
          )}
          </>
          )}
        </div>
      )}
    </div>
  );
}

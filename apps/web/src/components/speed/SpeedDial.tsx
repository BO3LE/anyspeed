"use client";

import { useCallback, useRef } from "react";
import {
  clampSpeed,
  describeSpeed,
  formatSpeed,
  formatSpeedTick,
  MAX_SPEED,
  MIN_SPEED,
  PAPER_SPEEDS,
  roundSpeed,
  speedToUnit,
  unitToSpeed,
} from "@/lib/speeds";

const W = 380;
const H = 268;
const CX = 190;
const CY = 204;
const R = 144;
const LABELLED = [0.5, 0.7, 1, 1.4, 2];
const PRESETS = [0.5, 0.7, 0.9, 1, 1.1, 1.4, 2];

function polar(unit: number, radius: number): [number, number] {
  const theta = Math.PI * (1 - unit);
  // Rounded so server and browser print identical coordinates.
  return [
    Math.round((CX + radius * Math.cos(theta)) * 100) / 100,
    Math.round((CY - radius * Math.sin(theta)) * 100) / 100,
  ];
}

function arcPath(fromUnit: number, toUnit: number, radius: number): string {
  const a = Math.min(fromUnit, toUnit);
  const b = Math.max(fromUnit, toUnit);
  const [x0, y0] = polar(a, radius);
  const [x1, y1] = polar(b, radius);
  return `M${x0} ${y0} A${radius} ${radius} 0 0 1 ${x1} ${y1}`;
}

/**
 * The speed dial: a half-circle from 0.5× to 2× on a log scale, so 1× sits at
 * the top and "twice as fast" is as far right as "half speed" is left.
 * Drag the handle, click the arc, or use the keyboard (←/→ fine, Shift for
 * coarse, PageUp/PageDown jump between the paper's 15 test speeds).
 */
export function SpeedDial({
  value,
  onChange,
  disabled = false,
  spinning = false,
  label = "Playback speed",
  showPresets = true,
  className = "",
}: {
  value: number;
  onChange: (speed: number) => void;
  disabled?: boolean;
  spinning?: boolean;
  label?: string;
  showPresets?: boolean;
  className?: string;
}) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragging = useRef(false);
  const unit = speedToUnit(value);
  const [hx, hy] = polar(unit, R);

  const set = useCallback(
    (speed: number) => {
      let s = roundSpeed(speed);
      if (Math.abs(s - 1) < 0.02) s = 1; // gentle detent at original speed
      onChange(Number(clampSpeed(s).toFixed(2)));
    },
    [onChange],
  );

  const fromPointer = useCallback(
    (clientX: number, clientY: number) => {
      const svg = svgRef.current;
      if (!svg) return;
      const rect = svg.getBoundingClientRect();
      const px = ((clientX - rect.left) / rect.width) * W;
      const py = ((clientY - rect.top) / rect.height) * H;
      let theta = Math.atan2(CY - py, px - CX);
      if (theta < 0) theta = px < CX ? Math.PI : 0;
      set(unitToSpeed(1 - theta / Math.PI));
    },
    [set],
  );

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (disabled) return;
    const fine = e.shiftKey ? 0.1 : 0.01;
    let next: number | null = null;
    switch (e.key) {
      case "ArrowRight":
      case "ArrowUp":
        next = value + fine;
        break;
      case "ArrowLeft":
      case "ArrowDown":
        next = value - fine;
        break;
      case "PageUp":
        next = PAPER_SPEEDS.find((s) => s > value + 1e-6) ?? MAX_SPEED;
        break;
      case "PageDown":
        next = [...PAPER_SPEEDS].reverse().find((s) => s < value - 1e-6) ?? MIN_SPEED;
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
    onChange(Number(clampSpeed(roundSpeed(next)).toFixed(2)));
  };

  const pointerHandlers = disabled
    ? {}
    : {
        onPointerDown: (e: React.PointerEvent<SVGElement>) => {
          dragging.current = true;
          e.currentTarget.setPointerCapture(e.pointerId);
          fromPointer(e.clientX, e.clientY);
        },
        onPointerMove: (e: React.PointerEvent<SVGElement>) => {
          if (dragging.current) fromPointer(e.clientX, e.clientY);
        },
        onPointerUp: () => {
          dragging.current = false;
        },
        onPointerCancel: () => {
          dragging.current = false;
        },
      };

  return (
    <div className={`grid justify-items-center gap-4 ${className}`}>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        className={`w-full max-w-[440px] select-none ${disabled ? "opacity-60" : ""}`}
        aria-hidden={false}
      >
        {/* Tick marks at the paper's 15 test speeds */}
        {PAPER_SPEEDS.map((s) => {
          const u = speedToUnit(s);
          const major = LABELLED.includes(s);
          const [x0, y0] = polar(u, R + 19);
          const [x1, y1] = polar(u, R + (major ? 30 : 25));
          return <line key={s} x1={x0} y1={y0} x2={x1} y2={y1} stroke="#191A23" strokeWidth={major ? 2.2 : 1.2} strokeLinecap="round" />;
        })}
        {LABELLED.map((s) => {
          const u = speedToUnit(s);
          // End labels sit under the ends of the arc; the others just outside it.
          const atEnd = u < 0.01 || u > 0.99;
          const [x, y] = atEnd ? [CX + (u < 0.5 ? -R : R), CY + 36] : polar(u, R + 44);
          return (
            <text
              key={s}
              x={x}
              y={y}
              dy="0.35em"
              textAnchor="middle"
              fontSize="13"
              fontWeight="600"
              fill="#191A23"
              fontFamily="var(--font-jetbrains-mono), monospace"
            >
              {formatSpeedTick(s)}
            </text>
          );
        })}

        {/* Track */}
        <path d={arcPath(0, 1, R)} fill="none" stroke="#191A23" strokeWidth="28" strokeLinecap="round" />
        <path d={arcPath(0, 1, R)} fill="none" stroke="#F3F3F3" strokeWidth="25.5" strokeLinecap="round" />
        {/* How far from original speed */}
        {Math.abs(unit - 0.5) > 0.004 && (
          <path d={arcPath(0.5, unit, R)} fill="none" stroke="#B9FF66" strokeWidth="25.5" strokeLinecap="butt" />
        )}
        <line x1={CX} y1={CY - R - 14} x2={CX} y2={CY - R + 14} stroke="#191A23" strokeWidth="2.2" />

        {/* Spinning record */}
        <g
          style={{
            transformOrigin: `${CX}px ${CY}px`,
            animation: spinning ? `spin ${(1.8 / value).toFixed(3)}s linear infinite` : undefined,
          }}
        >
          <circle cx={CX} cy={CY} r="46" fill="#191A23" />
          <circle cx={CX} cy={CY} r="38" fill="none" stroke="#FFFFFF" strokeOpacity="0.16" />
          <circle cx={CX} cy={CY} r="30" fill="none" stroke="#FFFFFF" strokeOpacity="0.16" />
          <circle cx={CX} cy={CY} r="17" fill="#B9FF66" />
          <circle cx={CX} cy={CY - 10} r="2.6" fill="#191A23" />
          <circle cx={CX} cy={CY} r="2.4" fill="#191A23" />
        </g>

        {/* Read-out */}
        <text x={CX} y={CY - 76} textAnchor="middle" fontSize="50" fontWeight="600" fill="#191A23" letterSpacing="-1.5">
          {formatSpeed(value)}
        </text>
        <text x={CX} y={CY - 53} textAnchor="middle" fontSize="15" fontWeight="500" fill="#4B4C57">
          {describeSpeed(value)}
        </text>

        {/* Wide invisible arc: the touch target. Only this area captures touches, so the page still scrolls elsewhere. */}
        <path
          d={arcPath(0, 1, R)}
          fill="none"
          stroke="transparent"
          strokeWidth="64"
          strokeLinecap="round"
          style={{ touchAction: "none", cursor: disabled ? "not-allowed" : "pointer" }}
          {...pointerHandlers}
        />

        {/* Handle */}
        <g
          role="slider"
          tabIndex={disabled ? -1 : 0}
          aria-label={label}
          aria-valuemin={MIN_SPEED}
          aria-valuemax={MAX_SPEED}
          aria-valuenow={value}
          aria-valuetext={`${formatSpeed(value)}, ${describeSpeed(value)}`}
          aria-disabled={disabled}
          aria-orientation="horizontal"
          onKeyDown={onKeyDown}
          style={{ touchAction: "none", cursor: disabled ? "not-allowed" : "grab", outlineOffset: 4 }}
          {...pointerHandlers}
        >
          <circle cx={hx} cy={hy + 3} r="19" fill="#191A23" />
          <circle cx={hx} cy={hy} r="19" fill="#B9FF66" stroke="#191A23" strokeWidth="1.6" />
          <circle cx={hx} cy={hy} r="6" fill="#191A23" />
        </g>
      </svg>

      {showPresets && (
        <div role="group" aria-label="Speed presets" className="flex max-w-[440px] flex-wrap justify-center gap-1.5">
          {PRESETS.map((s) => {
            const active = Math.abs(value - s) < 0.005;
            return (
              <button
                key={s}
                type="button"
                disabled={disabled}
                aria-pressed={active}
                onClick={() => onChange(s)}
                className={`num rounded-full border border-ink px-3 py-1.5 text-sm font-medium transition-colors ${
                  active ? "bg-ink text-paper" : "bg-paper hover:bg-lime"
                }`}
              >
                {formatSpeedTick(s)}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

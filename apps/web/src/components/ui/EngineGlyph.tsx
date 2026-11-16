import type { EngineName } from "@/lib/api/types";
import { ENGINES } from "@/lib/site";

/**
 * The two engines are told apart by shape as well as colour everywhere:
 * ● Classic (pink circle) and ▲ PeakNetFP (teal triangle).
 */
export function EngineGlyph({
  engine,
  size = 16,
  className,
  title,
}: {
  engine: EngineName;
  size?: number;
  className?: string;
  title?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      className={className}
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      style={{ flex: "none" }}
    >
      {engine === "classic" ? (
        <circle cx="8" cy="8" r="6.2" fill={ENGINES.classic.color} stroke="#191A23" strokeWidth="1.2" />
      ) : (
        <path
          d="M8 1.6 L14.9 13.6 H1.1 Z"
          fill={ENGINES.peaknet.color}
          stroke="#191A23"
          strokeWidth="1.2"
          strokeLinejoin="round"
        />
      )}
    </svg>
  );
}

export function EngineLabel({
  engine,
  size = 16,
  className = "",
  long = false,
}: {
  engine: EngineName;
  size?: number;
  className?: string;
  long?: boolean;
}) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap ${className}`}>
      <EngineGlyph engine={engine} size={size} />
      <span>{long ? ENGINES[engine].long : ENGINES[engine].name}</span>
    </span>
  );
}

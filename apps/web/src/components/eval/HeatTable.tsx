"use client";

import type { EngineName, EvalMatrix } from "@/lib/api/types";
import { ENGINES } from "@/lib/site";
import { formatSpeedTick } from "@/lib/speeds";
import { engineColor, mixHex, useElementWidth } from "../charts/kit";
import { EngineLabel } from "../ui/EngineGlyph";

/** A 0..1 rate as a percentage number: exact 0 and 100 stay bare, near-misses never round onto them. */
export function formatRateCell(v: number): string {
  if (v >= 1) return "100";
  if (v <= 0) return "0";
  const text = (v * 100).toFixed(1);
  if (text === "100.0") return ">99.9";
  if (text === "0.0") return "<0.1";
  return text;
}

/**
 * Length × speed grid for one engine, in the paper's table layout, shaded
 * light → dark in the engine's hue. Every value is printed, so this doubles as
 * the table view of the line chart. On narrow screens the table is transposed
 * (speeds as rows) so it never needs to scroll sideways.
 */
export function HeatTable({
  engine,
  speeds,
  lengths,
  matrix,
  selectedLength,
  onSelectLength,
  max = 1,
  format = formatRateCell,
  unitNote,
}: {
  engine: EngineName;
  speeds: number[];
  lengths: number[];
  matrix: EvalMatrix;
  selectedLength: number;
  onSelectLength: (lengthIndex: number) => void;
  max?: number;
  format?: (v: number) => string;
  unitNote: string;
}) {
  const [ref, width] = useElementWidth();
  const color = engineColor(engine);
  const transposed = width > 0 && width < 720;

  const cell = (li: number, si: number) => {
    const v = matrix[li]?.[si] ?? null;
    const selected = li === selectedLength;
    return (
      <td
        key={`${li}-${si}`}
        className={`num border border-paper p-0 text-center text-[0.8rem] ${selected ? "font-semibold" : ""}`}
        style={{
          background: v === null ? "#F3F3F3" : mixHex("#FFFFFF", color, 0.06 + 0.94 * Math.min(1, v / max)),
          color: "#191A23",
          boxShadow: selected ? "inset 0 0 0 1.5px #191A23" : undefined,
        }}
        title={`${ENGINES[engine].name}, ${lengths[li]} s clip at ${formatSpeedTick(speeds[si])}: ${
          v === null ? "not applicable" : `${format(v)}${unitNote === "%" ? "%" : ""}`
        }`}
      >
        <span className="block px-1 py-2">{v === null ? "–" : format(v)}</span>
      </td>
    );
  };

  const lengthHeader = (li: number, scope: "row" | "col") => (
    <th key={li} scope={scope} className="p-0.5 font-normal">
      <button
        type="button"
        onClick={() => onSelectLength(li)}
        aria-pressed={li === selectedLength}
        className={`num w-full whitespace-nowrap rounded-lg px-2 py-1.5 text-sm ${
          li === selectedLength ? "bg-ink text-paper" : "hover:bg-mist"
        }`}
      >
        {lengths[li]} s
      </button>
    </th>
  );

  return (
    <div ref={ref} className="w-full">
      <table className="w-full table-fixed border-collapse">
        <caption className="mb-2 text-left">
          <span className="inline-flex items-center gap-2 text-lg font-semibold">
            <EngineLabel engine={engine} size={17} />
          </span>
          <span className="ml-2 text-sm text-ink-soft">
            {unitNote === "%" ? "values in %" : unitNote} · {transposed ? "columns" : "rows"} are clip lengths
          </span>
        </caption>
        {transposed ? (
          <>
            <thead>
              <tr>
                <th scope="col" className="w-[4.2rem] p-1 text-left text-xs font-normal text-ink-soft">
                  speed
                </th>
                {lengths.map((_, li) => lengthHeader(li, "col"))}
              </tr>
            </thead>
            <tbody>
              {speeds.map((s, si) => (
                <tr key={s}>
                  <th scope="row" className="num p-1 text-left text-sm font-medium">
                    {formatSpeedTick(s)}
                  </th>
                  {lengths.map((_, li) => cell(li, si))}
                </tr>
              ))}
            </tbody>
          </>
        ) : (
          <>
            <thead>
              <tr>
                <th scope="col" className="w-[4.6rem] p-1 text-left text-xs font-normal text-ink-soft">
                  clip
                </th>
                {speeds.map((s) => (
                  <th key={s} scope="col" className="num p-1 text-center text-xs font-medium">
                    {formatSpeedTick(s)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {lengths.map((_, li) => (
                <tr key={li}>
                  {lengthHeader(li, "row")}
                  {speeds.map((_, si) => cell(li, si))}
                </tr>
              ))}
            </tbody>
          </>
        )}
      </table>
    </div>
  );
}

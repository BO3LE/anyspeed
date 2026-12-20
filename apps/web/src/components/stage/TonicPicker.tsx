"use client";

import { useState } from "react";
import { TONIC_NOTES, type TonicNote } from "@/lib/stage/contract";

/** How a tonic note reads in the list: sharps and flats with their signs. */
const shown = (note: TonicNote) => note.replace("#", "♯").replace(/^([A-G])b$/, "$1♭");

/**
 * The maqam's home note: found by the Studio, chosen by name (contract 1.3, any octave), or typed in Hz.
 * Choosing a note clears a typed frequency and the other way round, so only one is ever sent.
 */
export function TonicPicker({ note, hz, onNote, onHz, describedBy }: {
  note: TonicNote | "";
  hz: string;
  onNote: (note: TonicNote | "") => void;
  onHz: (hz: string) => void;
  describedBy?: string;
}) {
  const [typing, setTyping] = useState(hz !== "");
  const value = note !== "" ? note : typing ? "hz" : "";
  return (
    <div className="grid gap-1 text-sm" data-testid="tonic-picker">
      <label className="grid gap-1">
        <span className="font-medium">Tonic</span>
        <select
          className="field"
          value={value}
          aria-describedby={describedBy}
          data-testid="tonic-select"
          onChange={(event) => {
            const next = event.target.value;
            setTyping(next === "hz");
            onNote(next === "" || next === "hz" ? "" : (next as TonicNote));
            if (next !== "hz") onHz("");
          }}
        >
          <option value="">Find it for me</option>
          {TONIC_NOTES.map((name) => (
            <option key={name} value={name}>
              {shown(name)}
            </option>
          ))}
          <option value="hz">A frequency (Hz)…</option>
        </select>
      </label>
      {value === "hz" && (
        <input
          type="text"
          inputMode="decimal"
          className="field num"
          value={hz}
          onChange={(event) => onHz(event.target.value)}
          placeholder="e.g. 146.8"
          aria-label="Tonic in Hz"
          aria-describedby={describedBy}
        />
      )}
    </div>
  );
}

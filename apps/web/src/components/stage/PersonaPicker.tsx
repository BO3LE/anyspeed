"use client";

import Image from "next/image";
import { useRef, type KeyboardEvent } from "react";
import type { PersonaId } from "@/lib/stage/contract";
import type { StagePersona } from "@/lib/stage/personas";

/**
 * The personas as one radio group: Tab reaches the chosen one, the arrow keys move between them
 * and choose as they go, Home and End jump to the first and last.
 */
export function PersonaPicker({
  personas,
  activeId,
  onPick,
}: {
  personas: readonly StagePersona[];
  activeId: PersonaId;
  onPick: (id: PersonaId) => void;
}) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const last = personas.length - 1;
    let next: number | null = null;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") next = index === last ? 0 : index + 1;
    else if (event.key === "ArrowLeft" || event.key === "ArrowUp") next = index === 0 ? last : index - 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = last;
    if (next === null) return;
    event.preventDefault();
    event.stopPropagation();
    onPick(personas[next].persona.id);
    buttons.current[next]?.focus();
  };

  return (
    <div role="radiogroup" aria-label="Persona" className="grid grid-cols-2 gap-3">
      {personas.map(({ persona, avatar }, index) => {
        const active = persona.id === activeId;
        return (
          <button
            key={persona.id}
            ref={(element) => {
              buttons.current[index] = element;
            }}
            type="button"
            role="radio"
            aria-checked={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onPick(persona.id)}
            onKeyDown={(event) => onKeyDown(event, index)}
            className={`group flex min-w-0 items-center gap-2.5 rounded-2xl border border-ink p-2.5 text-left transition-transform hover:-translate-y-0.5 sm:gap-3 sm:p-3 ${
              active ? "bg-ink text-paper shadow-hard-lime on-dark" : "bg-paper text-ink shadow-hard-sm"
            }`}
          >
            <span
              aria-hidden
              className="relative grid size-10 flex-none place-items-center overflow-hidden rounded-full border border-ink text-lg font-semibold text-paper sm:size-12"
              style={{ background: `radial-gradient(circle at 35% 30%, ${avatar.colors.glow}, ${avatar.colors.accent} 55%, ${avatar.colors.backdrop})` }}
            >
              {avatar.poster_url ? <Image src={avatar.poster_url} alt="" fill sizes="48px" className="object-cover object-top" /> : persona.name.charAt(0)}
            </span>
            <span className="min-w-0">
              <span className="flex items-baseline gap-2">
                <span className="truncate text-lg font-medium leading-tight">{persona.name}</span>
                <span aria-hidden className={`num hidden text-xs sm:inline ${active ? "text-lime" : "text-ink-soft"}`}>
                  {index < 9 ? index + 1 : ""}
                </span>
              </span>
              <span className={`block truncate text-sm ${active ? "text-paper/80" : "text-ink-soft"}`}>{persona.style}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}

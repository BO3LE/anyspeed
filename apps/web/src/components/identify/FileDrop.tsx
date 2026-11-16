"use client";

import { useRef, useState } from "react";
import { UploadIcon } from "../ui/Icons";

const ACCEPT = "audio/*,video/mp4,video/webm,.mp3,.wav,.m4a,.aac,.ogg,.oga,.opus,.flac,.webm,.mp4";

/** Drag-and-drop / click-to-choose audio file input. */
export function FileDrop({
  onFile,
  disabled = false,
  compact = false,
}: {
  onFile: (file: File) => void;
  disabled?: boolean;
  compact?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [over, setOver] = useState(false);

  const input = (
    <input
      ref={inputRef}
      type="file"
      accept={ACCEPT}
      className="sr-only"
      disabled={disabled}
      aria-label="Choose an audio file to identify"
      tabIndex={-1}
      onChange={(e) => {
        const file = e.target.files?.[0];
        e.target.value = "";
        if (file) onFile(file);
      }}
    />
  );

  if (compact) {
    return (
      <>
        {input}
        <button type="button" className="btn btn-ghost" disabled={disabled} onClick={() => inputRef.current?.click()}>
          <UploadIcon size={20} /> Upload a file
        </button>
      </>
    );
  }

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (disabled) return;
        const file = e.dataTransfer.files?.[0];
        if (file) onFile(file);
      }}
      className={`flex h-full flex-col items-center justify-center gap-4 rounded-[1.6rem] border-2 border-dashed p-6 text-center transition-colors ${
        over ? "border-ink bg-lime" : "border-ink/45 bg-paper"
      } ${disabled ? "opacity-50" : ""}`}
    >
      {input}
      <span className="grid size-14 place-items-center rounded-full border border-ink bg-mist">
        <UploadIcon size={26} />
      </span>
      <div>
        <p className="text-xl font-semibold">Drop an audio file here</p>
        <p className="mt-1 text-ink-soft">MP3, WAV, M4A, OGG or FLAC. Long files let you pick which 10 seconds to send.</p>
      </div>
      <button type="button" className="btn btn-dark" disabled={disabled} onClick={() => inputRef.current?.click()}>
        Choose a file
      </button>
    </div>
  );
}

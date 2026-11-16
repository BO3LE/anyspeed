"use client";

import { useEffect } from "react";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="container-page py-20 md:py-28">
      <p className="eyebrow text-ink-soft">Unexpected error</p>
      <h1 className="mt-3 text-4xl font-medium tracking-tight md:text-5xl">
        <span className="hl">Something broke</span> on this page.
      </h1>
      <p className="mt-4 max-w-xl text-lg text-ink-soft">
        This is a bug in the website, not in your audio. Reloading usually fixes it.
      </p>
      <button type="button" onClick={reset} className="btn btn-primary mt-8">
        Try again
      </button>
    </div>
  );
}

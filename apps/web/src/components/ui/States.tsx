import type { ReactNode } from "react";
import { ApiError } from "@/lib/api/errors";
import { RetryIcon, WarnIcon } from "./Icons";

export function Spinner({ size = 20, className = "" }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      className={`animate-spin ${className}`}
      aria-hidden
      style={{ flex: "none" }}
    >
      <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeOpacity="0.2" strokeWidth="3" />
      <path d="M12 3a9 9 0 0 1 9 9" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function LoadingBlock({ label = "Loading…", className = "" }: { label?: string; className?: string }) {
  return (
    <div
      role="status"
      className={`flex min-h-40 items-center justify-center gap-3 rounded-3xl border border-dashed border-ink/40 bg-mist p-8 text-ink-soft ${className}`}
    >
      <Spinner />
      <span>{label}</span>
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <span aria-hidden className={`block animate-pulse-soft rounded-lg bg-ink/10 ${className}`} />;
}

/** Turn any thrown value into words a visitor can act on. Never hides a failure behind fake data. */
export function describeError(error: unknown): { title: string; message: string } {
  if (error instanceof ApiError) {
    if (error.unreachable) {
      return {
        title: "The recognition engine is not reachable",
        message:
          "The website is up, but the API behind it did not answer. It may be starting up or offline. Nothing is shown here until it responds.",
      };
    }
    if (error.code === "clip_too_short") {
      return { title: "That clip is too short", message: "The engines need at least 1 second of audio." };
    }
    if (error.code === "clip_too_large") {
      return { title: "That clip is too large", message: "Clips are limited to 30 seconds (4 MB)." };
    }
    if (error.status === 404) {
      return { title: "Not found", message: error.message };
    }
    return { title: "The API reported an error", message: `${error.message} (${error.code})` };
  }
  if (error instanceof Error) return { title: "Something went wrong", message: error.message };
  return { title: "Something went wrong", message: "An unexpected error occurred." };
}

export function ErrorState({
  error,
  onRetry,
  title,
  className = "",
  compact = false,
}: {
  error: unknown;
  onRetry?: () => void;
  title?: string;
  className?: string;
  compact?: boolean;
}) {
  const d = describeError(error);
  return (
    <div
      role="alert"
      className={`rounded-3xl border border-ink bg-fail-wash ${compact ? "p-4" : "p-6 md:p-8"} ${className}`}
    >
      <div className="flex items-start gap-3">
        <span className="mt-0.5 grid size-9 flex-none place-items-center rounded-full border border-ink bg-paper">
          <WarnIcon />
        </span>
        <div className="min-w-0">
          <p className={`font-semibold ${compact ? "text-base" : "text-lg"}`}>{title ?? d.title}</p>
          <p className="mt-1 text-ink-soft">{d.message}</p>
          {onRetry && (
            <button type="button" onClick={onRetry} className="btn btn-ghost btn-sm mt-4">
              <RetryIcon /> Try again
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  children,
  action,
  className = "",
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={`rounded-3xl border border-dashed border-ink/50 bg-mist p-8 text-center md:p-12 ${className}`}>
      <p className="text-xl font-semibold">{title}</p>
      {children && <div className="mx-auto mt-2 max-w-prose text-ink-soft">{children}</div>}
      {action && <div className="mt-5 flex justify-center">{action}</div>}
    </div>
  );
}

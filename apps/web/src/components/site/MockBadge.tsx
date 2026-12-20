import { IS_MOCK } from "@/lib/api/client";

/** Strip across the top of every page while mock mode is on. Renders nothing otherwise. */
export function MockBanner() {
  if (!IS_MOCK) return null;
  return (
    <div
      role="note"
      className="border-b border-ink bg-[repeating-linear-gradient(135deg,#191a23_0_14px,#2b2c38_14px_28px)] px-4 py-1.5 text-center text-sm text-lime"
    >
      <span className="num font-bold tracking-widest">MOCK DATA</span>
      <span className="text-paper/85"> — every result and number on this site is invented for development.</span>
    </div>
  );
}

/** Always-visible corner badge while mock mode is on. */
export function MockBadge() {
  if (!IS_MOCK) return null;
  return (
    <div
      data-testid="mock-badge"
      className="num pointer-events-none fixed bottom-2 right-2 z-50 rounded-full border border-ink bg-lime px-2 py-1 text-[10px] font-bold tracking-widest text-ink shadow-hard-sm sm:bottom-4 sm:right-3 sm:px-3 sm:py-1.5 sm:text-xs"
    >
      MOCK DATA
    </div>
  );
}

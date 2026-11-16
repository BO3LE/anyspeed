import type { IdentifyResponse } from "@/lib/api/types";
import { formatMs, formatSeconds } from "@/lib/format";
import { verdictFor } from "@/lib/verdict";
import { SectionHeading } from "../ui/PageHeader";
import { EngineCard } from "./EngineCard";
import { WhyPanels } from "./WhyPanels";

const SOURCE_LABEL = { mic: "microphone", file: "uploaded file", speedlab: "Speed Lab" } as const;
const QUIET_DB = -50;

/** Result of one run: verdict line, ● vs ▲ cards, then the visual explanation. */
export function Scoreboard({ response, headingId }: { response: IdentifyResponse; headingId?: string }) {
  const verdict = verdictFor(response);
  const tone = { good: "bg-lime", mixed: "bg-peaknet-tint", bad: "bg-mist" }[verdict.tone];
  const { clip } = response;
  const quiet = clip.source !== "speedlab" && clip.rms_db < QUIET_DB;

  return (
    <div className="grid grid-cols-1 gap-8" data-testid="scoreboard" data-agreement={response.agreement}>
      <div className={`animate-rise rounded-[1.75rem] border border-ink p-5 shadow-hard md:p-7 ${tone}`}>
        <p className="eyebrow">Verdict</p>
        <p id={headingId} tabIndex={-1} className="mt-1.5 text-2xl font-medium leading-snug outline-none md:text-[1.75rem]" data-testid="verdict">
          {verdict.text}
        </p>
        <p className="num mt-3 text-sm">
          {formatSeconds(clip.duration_s)} clip from the {SOURCE_LABEL[clip.source]} · level{" "}
          {clip.rms_db.toFixed(0)} dBFS · answered in {formatMs(response.timing_ms.total)}
        </p>
        {quiet && (
          <p className="mt-3 rounded-xl border border-ink bg-paper px-3 py-2 text-sm">
            That clip was very quiet. Move closer to the speaker or turn the music up and try again.
          </p>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <EngineCard result={response.engines.classic} truth={response.truth} clipDuration={clip.duration_s} />
        <EngineCard
          result={response.engines.peaknet}
          truth={response.truth}
          clipDuration={clip.duration_s}
          delayMs={120}
        />
      </div>

      <section aria-label="How each engine saw the clip" className="mt-4">
        <SectionHeading title="How each engine saw it">
          Both start from the same constellation of spectral peaks. What they do with it is where they differ.
        </SectionHeading>
        <WhyPanels response={response} />
      </section>
    </div>
  );
}

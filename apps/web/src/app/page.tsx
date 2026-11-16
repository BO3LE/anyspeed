import Link from "next/link";
import { SpeedDemo } from "@/components/home/SpeedDemo";
import { StatsStrip } from "@/components/home/StatsStrip";
import { EngineGlyph, EngineLabel } from "@/components/ui/EngineGlyph";
import { ArrowIcon, DialIcon, MicIcon } from "@/components/ui/Icons";
import { SectionHeading } from "@/components/ui/PageHeader";

function StepArt({ step }: { step: 1 | 2 | 3 }) {
  const stars: [number, number, number][] = [
    [18, 62, 2.4], [34, 30, 3], [52, 70, 2], [66, 44, 3.4], [84, 20, 2.2], [98, 58, 3], [116, 36, 2.4],
    [130, 72, 2], [146, 26, 3.2], [160, 54, 2.6], [176, 40, 2], [190, 66, 3],
  ];
  return (
    <svg viewBox="0 0 208 92" className="w-full rounded-2xl bg-ink" aria-hidden>
      {step === 2 &&
        [[1, 3], [1, 4], [3, 5], [5, 6], [6, 8], [8, 9], [9, 11]].map(([a, b], i) => (
          <line key={i} x1={stars[a][0]} y1={stars[a][1]} x2={stars[b][0]} y2={stars[b][1]} stroke="#F0418C" strokeWidth="1.4" />
        ))}
      {step === 2 &&
        [0, 1, 2].map((i) => (
          <rect key={i} x={10 + i * 62} y={6} width={64} height={80} rx="8" fill="none" stroke="#6EC6D9" strokeWidth="1.4" strokeDasharray="4 3" />
        ))}
      {step === 3 && (
        <>
          <line x1="14" y1="80" x2="194" y2="80" stroke="#FFFFFF" strokeOpacity="0.35" />
          <line x1="14" y1="80" x2="100" y2="10" stroke="#FFFFFF" strokeOpacity="0.5" strokeDasharray="5 4" />
          <line x1="14" y1="80" x2="194" y2="24" stroke="#6EC6D9" strokeWidth="2.5" strokeLinecap="round" />
          {[0, 1, 2, 3, 4, 5].map((i) => {
            const x = 30 + i * 30;
            const y = 80 - (x - 14) * (56 / 180);
            return <path key={i} d={`M${x} ${y - 5} L${x + 4.8} ${y + 3.6} H${x - 4.8} Z`} fill="#2FA8C4" stroke="#FFFFFF" strokeWidth="0.8" />;
          })}
        </>
      )}
      {step !== 3 &&
        stars.map(([x, y, r], i) => (
          <circle key={i} cx={x} cy={y} r={r} fill={i % 4 === 1 ? "#B9FF66" : "#FFFFFF"} className={step === 1 ? "animate-twinkle" : undefined} style={step === 1 ? { animationDelay: `${i * 0.19}s` } : undefined} />
        ))}
    </svg>
  );
}

const STEPS: { n: 1 | 2 | 3; title: string; body: React.ReactNode }[] = [
  {
    n: 1,
    title: "Listen",
    body: (
      <>
        Ten seconds from your microphone or a file. The sound becomes a spectrogram, and only its loudest peaks
        are kept — a <strong>constellation</strong> of stars. Both engines start from it.
      </>
    ),
  },
  {
    n: 2,
    title: "Fingerprint it twice",
    body: (
      <>
        <EngineGlyph engine="classic" size={13} className="inline -translate-y-px" /> Classic links pairs of
        stars and hashes each pair as (f1, f2, Δt).{" "}
        <EngineGlyph engine="peaknet" size={13} className="inline -translate-y-px" /> PeakNetFP hands each
        second of stars to a small neural network and gets back a 128-number fingerprint.
      </>
    ),
  },
  {
    n: 3,
    title: "Match, and read the speed",
    body: (
      <>
        Classic needs its hashes to line up at exactly 1×. PeakNetFP matches second by second, so a faster or
        slower song still lines up — and the <strong>slope of that line is the playback speed</strong>.
      </>
    ),
  },
];

const EXPLORE = [
  { href: "/speed-lab", title: "Speed Lab", text: "Stretch any library song from 0.5× to 2× and test both engines on it.", tone: "bg-lime" },
  { href: "/evaluation", title: "Evaluation", text: "Hit rates at 15 speeds and five clip lengths, measured the paper's way.", tone: "bg-mist" },
  { href: "/library", title: "Library", text: "Every song the engines know, with previews, licenses and credits.", tone: "bg-mist" },
  { href: "/about", title: "Two papers, two roles", text: "Which paper each part of the system comes from, and what is out of scope.", tone: "bg-peaknet-tint" },
] as const;

export default function HomePage() {
  return (
    <>
      <section className="container-page grid grid-cols-1 items-center gap-10 pb-14 pt-10 md:pt-16 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-14">
        <div>
          <p className="eyebrow mb-5 inline-flex flex-wrap items-center gap-x-3 gap-y-1 text-ink-soft">
            <EngineLabel engine="classic" size={13} /> <span aria-hidden>vs</span> <EngineLabel engine="peaknet" size={13} />
            <span>· two papers, one clip</span>
          </p>
          <h1 className="text-[2.6rem] font-medium leading-[1.12] tracking-tight sm:text-6xl lg:text-[4.1rem]">
            Name that song — <span className="hl">at any speed.</span>
          </h1>
          <p className="mt-6 max-w-xl text-xl leading-relaxed text-ink-soft">
            Speed a song up or slow it down and ordinary song recognition stops working. AnySpeed runs two
            recognisers on the same 10-second clip — a classic Shazam-style matcher and PeakNetFP, a 2025 neural
            fingerprint — and shows you which one still gets it, from 0.5× to 2×.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/identify" className="btn btn-primary px-7 py-4 text-lg">
              <MicIcon size={22} /> Identify a song
            </Link>
            <Link href="/speed-lab" className="btn btn-ghost px-7 py-4 text-lg">
              <DialIcon size={22} /> Open the Speed Lab
            </Link>
          </div>
          <p className="mt-5 text-sm text-ink-soft">Audio is processed to identify the song and is not stored.</p>
        </div>
        <SpeedDemo />
      </section>

      <section aria-label="The system in numbers" className="container-page">
        <StatsStrip />
      </section>

      <section aria-labelledby="how" className="container-page pt-16 md:pt-24">
        <SectionHeading id="how" title="How it works">
          Three steps. The first is shared; the other two are where a 2006 idea and a 2025 idea part ways.
        </SectionHeading>
        <ol className="grid gap-6 md:grid-cols-3">
          {STEPS.map((s) => (
            <li key={s.n} className="card flex flex-col gap-4 p-6 md:p-7">
              <StepArt step={s.n} />
              <h3 className="flex items-center gap-3 text-2xl font-semibold tracking-tight">
                <span className="num grid size-9 flex-none place-items-center rounded-full border border-ink bg-lime text-base">{s.n}</span>
                {s.title}
              </h3>
              <p className="text-lg leading-relaxed text-ink-soft [&_strong]:text-ink">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="explore" className="container-page pt-16 md:pt-24">
        <SectionHeading id="explore" title="Look around">
          Everything here runs on the real engines and a library of Creative Commons music.
        </SectionHeading>
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {EXPLORE.map((e) => (
            <li key={e.href}>
              <Link href={e.href} className={`card lift flex h-full flex-col gap-3 p-6 ${e.tone}`}>
                <span className="text-2xl font-semibold tracking-tight">{e.title}</span>
                <span className="text-ink-soft">{e.text}</span>
                <span className="mt-auto grid size-10 place-items-center rounded-full bg-ink text-lime">
                  <ArrowIcon size={20} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

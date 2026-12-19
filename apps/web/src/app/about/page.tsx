import type { Metadata } from "next";
import Link from "next/link";
import { EngineGlyph, EngineLabel } from "@/components/ui/EngineGlyph";
import { CheckIcon, CrossIcon, ExternalIcon } from "@/components/ui/Icons";
import { PageHeader, SectionHeading } from "@/components/ui/PageHeader";
import type { EngineName } from "@/lib/api/types";

export const metadata: Metadata = {
  title: "About & papers",
  description:
    "Two papers, two roles: how the Shazam algorithm (Wang, 2003/2006) and PeakNetFP (ISMIR 2025) map onto AnySpeed's code, what is in and out of scope, and all citations and licenses.",
};

const MAPPING: { idea: string; paper: string; where: string; engines: EngineName[] }[] = [
  { idea: "Spectral peaks (constellation map)", paper: "Shazam 2006", where: "Peak picking in both engines", engines: ["classic", "peaknet"] },
  { idea: "(f1, f2, Δt) hash + diagonal match", paper: "Shazam 2006", where: "Classic engine", engines: ["classic"] },
  { idea: "PointNet++ fingerprint + Faiss search", paper: "PeakNetFP 2025", where: "PeakNetFP engine (authors' weights)", engines: ["peaknet"] },
  { idea: "Test speeds 0.5× → 2×", paper: "PeakNetFP 2025", where: "Speed Lab + speed sweep", engines: ["peaknet"] },
  { idea: "Clip lengths 2, 3, 5, 6, 10 s", paper: "PeakNetFP 2025", where: "Evaluation dashboard", engines: ["peaknet"] },
  { idea: "FMA music dataset", paper: "PeakNetFP 2025", where: "Our song library", engines: ["peaknet"] },
  // Not from either paper: said so in the table, so nobody credits it to the authors.
  { idea: "Pitch search: undo a pitch shift by resampling, then ask the network again", paper: "Our addition", where: "Around the unchanged PeakNetFP engine", engines: ["peaknet"] },
];

const IN_SCOPE = [
  "Identify a song from a short clip (microphone or file)",
  "Speeds from 0.5× to 2×",
  "Pitch shifts from −6 to +6 semitones (our own search around PeakNetFP)",
  "Two engines side by side",
  "A library of FMA songs",
  "Evaluation the paper's way",
  "A web app for phone and laptop",
];

const OUT_OF_SCOPE = [
  "Retraining the network for pitch (the paper's future work); pitch shifts beyond ±7 semitones",
  "Songs outside our library",
  "Live performances and covers",
  "Training a new model from scratch",
  "An app-store release",
];

const SOFTWARE: { name: string; license: string; use: string }[] = [
  { name: "Next.js, React", license: "MIT", use: "the website" },
  { name: "Tailwind CSS", license: "MIT", use: "styling" },
  { name: "SWR", license: "MIT", use: "loading data from the API" },
  { name: "d3-scale, d3-shape", license: "ISC", use: "chart scales and line shapes" },
  { name: "Signalsmith Stretch", license: "MIT", use: "time-stretching and pitch-shifting in the Speed Lab" },
  { name: "Space Grotesk, JetBrains Mono (via Fontsource)", license: "SIL OFL 1.1", use: "typefaces" },
];

function Ext({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="link inline-flex items-center gap-1">
      {children} <ExternalIcon size={12} />
    </a>
  );
}

function PaperTag({ paper }: { paper: string }) {
  const classic = paper.startsWith("Shazam");
  const ours = paper.startsWith("Our");
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-ink px-2.5 py-0.5 text-sm font-medium ${ours ? "bg-paper" : classic ? "bg-classic-wash" : "bg-peaknet-wash"}`}
    >
      {!ours && <EngineGlyph engine={classic ? "classic" : "peaknet"} size={12} />}
      {paper}
    </span>
  );
}

export default function AboutPage() {
  return (
    <>
      <PageHeader title="About & papers">
        AnySpeed is a course project that puts a 2006 idea and a 2025 idea on the same clip, so you can see what
        the newer one fixes.
      </PageHeader>

      <div className="container-page grid grid-cols-1 gap-16 md:gap-24">
        <section aria-labelledby="roles">
          <SectionHeading id="roles" title="Two papers, two roles">
            One is the baseline everybody knows. The other is the method we are studying.
          </SectionHeading>
          <div className="grid gap-6 lg:grid-cols-2">
            <article className="card overflow-hidden">
              <header className="border-b border-ink bg-[#F683B4] px-6 py-4 md:px-8">
                <p className="eyebrow">The baseline</p>
                <h3 className="mt-1 text-2xl font-semibold tracking-tight">
                  <EngineLabel engine="classic" size={20} long />
                </h3>
              </header>
              <div className="grid gap-3 p-6 text-lg leading-relaxed md:p-8">
                <p>
                  Avery Wang&rsquo;s Shazam algorithm (2003, 2006). It keeps the loudest peaks of the
                  spectrogram, pairs them up, and stores each pair as a hash of two frequencies and the time
                  between them: (f1, f2, Δt).
                </p>
                <p className="text-ink-soft">
                  A clip matches when many of its hashes line up on one diagonal of slope 1 in (clip time, song
                  time). Play the song faster or slower and Δt changes and the diagonal tilts, so the match
                  disappears. That weakness is the reason this project exists.
                </p>
              </div>
            </article>
            <article className="card overflow-hidden">
              <header className="border-b border-ink bg-peaknet-tint px-6 py-4 md:px-8">
                <p className="eyebrow">The method under study</p>
                <h3 className="mt-1 text-2xl font-semibold tracking-tight">
                  <EngineLabel engine="peaknet" size={20} long />
                </h3>
              </header>
              <div className="grid gap-3 p-6 text-lg leading-relaxed md:p-8">
                <p>
                  PeakNetFP (Cortès-Sebastià et al., ISMIR 2025) starts from the same spectral peaks. Each
                  one-second segment&rsquo;s 256 peaks go through a small PointNet++ network that turns them into
                  a 128-dimensional fingerprint, which is looked up with Faiss.
                </p>
                <p className="text-ink-soft">
                  The paper reports a top-1 hit rate above 90% from 0.5× to 2×. We run the authors&rsquo; trained
                  weights; we did not train a model. Because it matches segment by segment, the slope of its
                  match line is the playback speed — which is how the app can say &ldquo;this clip was played at
                  1.35×&rdquo;.
                </p>
              </div>
            </article>
          </div>
        </section>

        <section aria-labelledby="mapping">
          <SectionHeading id="mapping" title="From paper to code">
            Where each idea comes from and where it lives in AnySpeed.
          </SectionHeading>

          <div className="card hidden overflow-hidden md:block">
            <table className="w-full border-collapse text-left">
              <thead className="border-b border-ink bg-mist">
                <tr>
                  <th scope="col" className="px-6 py-4 font-semibold">Idea</th>
                  <th scope="col" className="px-4 py-4 font-semibold">From</th>
                  <th scope="col" className="px-6 py-4 font-semibold">In AnySpeed</th>
                </tr>
              </thead>
              <tbody>
                {MAPPING.map((m) => (
                  <tr key={m.idea} className="border-b border-ink/10 last:border-0">
                    <th scope="row" className="px-6 py-4 text-lg font-medium">{m.idea}</th>
                    <td className="px-4 py-4"><PaperTag paper={m.paper} /></td>
                    <td className="px-6 py-4 text-lg text-ink-soft">{m.where}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="grid gap-4 md:hidden">
            {MAPPING.map((m) => (
              <li key={m.idea} className="card p-5">
                <p className="text-lg font-semibold leading-snug">{m.idea}</p>
                <p className="mt-2"><PaperTag paper={m.paper} /></p>
                <p className="mt-2 text-ink-soft">→ {m.where}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="scope">
          <SectionHeading id="scope" title="Scope">
            What we set out to build, and what we deliberately left alone.
          </SectionHeading>
          <div className="grid gap-6 md:grid-cols-2">
            <div className="card bg-lime p-6 md:p-8">
              <h3 className="text-2xl font-semibold tracking-tight">In scope</h3>
              <ul className="mt-4 grid gap-3 text-lg">
                {IN_SCOPE.map((item) => (
                  <li key={item} className="flex items-start gap-3">
                    <span className="mt-0.5 grid size-6 flex-none place-items-center rounded-full bg-ink text-lime">
                      <CheckIcon size={14} />
                    </span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>
            <div className="card bg-mist p-6 md:p-8">
              <h3 className="text-2xl font-semibold tracking-tight">Out of scope</h3>
              <ul className="mt-4 grid gap-3 text-lg">
                {OUT_OF_SCOPE.map((item) => (
                  <li key={item} className="flex items-start gap-3">
                    <span className="mt-0.5 grid size-6 flex-none place-items-center rounded-full border border-ink bg-paper">
                      <CrossIcon size={13} />
                    </span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section aria-labelledby="licenses" id="licenses" className="scroll-mt-24">
          <SectionHeading id="citations" title="Citations and licenses" />
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="card p-6 md:p-8">
              <h3 className="flex items-center gap-2 text-xl font-semibold">
                <EngineGlyph engine="classic" size={17} /> The Shazam algorithm
              </h3>
              <ul className="mt-4 grid gap-4 leading-relaxed">
                <li>
                  A. Wang, &ldquo;The Shazam Music Recognition Service&rdquo;, <em>Communications of the ACM</em>{" "}
                  49(8), 2006. <Ext href="https://doi.org/10.1145/1145287.1145312">doi:10.1145/1145287.1145312</Ext>
                </li>
                <li>
                  A. Wang, &ldquo;An Industrial-Strength Audio Search Algorithm&rdquo;, ISMIR 2003.
                </li>
              </ul>
              <p className="mt-4 text-ink-soft">
                The Classic engine is our own implementation of the published method.
              </p>
            </div>

            <div className="card p-6 md:p-8">
              <h3 className="flex items-center gap-2 text-xl font-semibold">
                <EngineGlyph engine="peaknet" size={17} /> PeakNetFP
              </h3>
              <p className="mt-4 leading-relaxed">
                G. Cortès-Sebastià, B. Martin, E. Molina, X. Serra, R. Hennequin, &ldquo;PeakNetFP: Peak-based
                Neural Audio Fingerprinting Robust to Extreme Time Stretching&rdquo;, ISMIR 2025.{" "}
                <Ext href="https://arxiv.org/abs/2506.21086">arXiv:2506.21086</Ext>
              </p>
              <ul className="mt-4 grid gap-2 leading-relaxed">
                <li>
                  Code: <Ext href="https://github.com/guillemcortes/peaknetfp">github.com/guillemcortes/peaknetfp</Ext>{" "}
                  — CC BY-NC-SA 4.0. Our engine is adapted from it and keeps that license and attribution.
                </li>
                <li>
                  Trained weights: <Ext href="https://doi.org/10.5281/zenodo.15782389">Zenodo 10.5281/zenodo.15782389</Ext>
                </li>
              </ul>
              <p className="mt-4 text-ink-soft">Used here for a non-commercial course project.</p>
            </div>

            <div className="card p-6 md:p-8">
              <h3 className="text-xl font-semibold">Music</h3>
              <p className="mt-4 leading-relaxed">
                Audio comes from the <Ext href="https://freemusicarchive.org/">Free Music Archive (FMA)</Ext>, via
                the neural-audio-fp dataset. Every track keeps its own Creative Commons license; the{" "}
                <Link href="/library" className="link">Library</Link> shows the license and a link to the
                track&rsquo;s page for each song.
              </p>
              <p className="mt-4 text-ink-soft">
                Clips you record or upload are processed to identify the song and are not stored.
              </p>
            </div>

            <div className="card p-6 md:p-8">
              <h3 className="text-xl font-semibold">Open-source software in this website</h3>
              <ul className="mt-4 grid gap-2.5">
                {SOFTWARE.map((s) => (
                  <li key={s.name} className="flex flex-wrap items-baseline justify-between gap-x-4 border-b border-ink/10 pb-2.5 last:border-0 last:pb-0">
                    <span>
                      <span className="font-medium">{s.name}</span> <span className="text-ink-soft">— {s.use}</span>
                    </span>
                    <span className="num text-sm">{s.license}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      </div>
    </>
  );
}

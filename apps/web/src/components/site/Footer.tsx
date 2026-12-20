import Link from "next/link";
import { LOGS_URL, NAV_LINKS } from "@/lib/site";
import { EngineGlyph } from "../ui/EngineGlyph";
import { ExternalIcon } from "../ui/Icons";
import { LogoMark } from "./Logo";

export function Footer() {
  return (
    <footer className="on-dark mt-20 md:mt-28">
      <div className="container-page">
        <div className="rounded-t-[2.8rem] bg-ink px-6 pb-8 pt-10 text-paper md:px-14 md:pt-14">
          <div className="flex flex-col gap-10 lg:flex-row lg:justify-between">
            <div className="max-w-md">
              <div className="flex items-center gap-2.5">
                <LogoMark />
                <span className="text-2xl font-semibold tracking-tight">AnySpeed</span>
              </div>
              <p className="mt-4 text-paper/75">
                Two papers on one clip: <EngineGlyph engine="classic" size={13} className="inline -translate-y-px" />{" "}
                the Shazam algorithm (Wang, 2003/2006) and{" "}
                <EngineGlyph engine="peaknet" size={13} className="inline -translate-y-px" /> PeakNetFP
                (Cortès-Sebastià et al., ISMIR 2025).
              </p>
              <p className="mt-3 text-sm text-paper/60">
                Audio is processed to identify the song and is not stored.
              </p>
            </div>

            <nav aria-label="Footer">
              <ul className="grid grid-cols-2 gap-x-10 gap-y-2.5 sm:grid-cols-3">
                {NAV_LINKS.map((link) => (
                  <li key={link.href}>
                    <Link href={link.href} prefetch={link.prefetch} className="link text-lg">
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          </div>

          <div className="mt-10 flex flex-col gap-3 border-t border-paper/25 pt-6 text-sm text-paper/75 sm:flex-row sm:items-center sm:justify-between">
            <p>Selected Topics in CS · course project</p>
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
              <Link href="/about#licenses" className="link">
                Papers &amp; licenses
              </Link>
              {LOGS_URL && (
                <a href={LOGS_URL} className="link inline-flex items-center gap-1.5" rel="noopener">
                  AI build log <ExternalIcon />
                </a>
              )}
            </div>
          </div>
        </div>
      </div>
    </footer>
  );
}

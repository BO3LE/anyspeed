"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { NAV_LINKS } from "@/lib/site";
import { CrossIcon, MenuIcon } from "../ui/Icons";
import { Logo } from "./Logo";

export function Header() {
  const pathname = usePathname();
  // The menu remembers which page it was opened on, so navigating closes it.
  const [openOn, setOpenOn] = useState<string | null>(null);
  const open = openOn === pathname;

  return (
    <header className="sticky top-0 z-40 border-b border-ink/10 bg-paper/90 backdrop-blur">
      <div className="container-page flex h-[72px] items-center justify-between gap-4">
        <Link href="/" aria-label="AnySpeed — home" className="rounded-xl">
          <Logo />
        </Link>

        <nav aria-label="Main" className="hidden items-center gap-1 lg:flex">
          {NAV_LINKS.map((link) => {
            const active = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                prefetch={link.prefetch}
                aria-current={active ? "page" : undefined}
                className={`whitespace-nowrap rounded-xl px-3.5 py-2 text-[1.02rem] transition-colors hover:bg-mist ${
                  active ? "bg-ink text-paper hover:bg-ink" : ""
                }`}
              >
                {link.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          {/* Between lg and xl the seven links need the room, and "Identify" is the first of them. */}
          <Link href="/identify" className="btn btn-primary btn-sm hidden whitespace-nowrap sm:inline-flex lg:hidden xl:inline-flex xl:px-5 xl:py-2.5 xl:text-base">
            Identify a song
          </Link>
          <button
            type="button"
            className="grid size-11 place-items-center rounded-xl border border-ink lg:hidden"
            aria-expanded={open}
            aria-controls="mobile-nav"
            onClick={() => setOpenOn(open ? null : pathname)}
          >
            <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
            {open ? <CrossIcon /> : <MenuIcon />}
          </button>
        </div>
      </div>

      {open && (
        <nav id="mobile-nav" aria-label="Main" className="border-t border-ink/10 bg-paper lg:hidden">
          <ul className="container-page grid gap-1 py-3">
            {NAV_LINKS.map((link) => {
              const active = pathname === link.href;
              return (
                <li key={link.href}>
                  <Link
                    href={link.href}
                    prefetch={link.prefetch}
                    aria-current={active ? "page" : undefined}
                    onClick={() => setOpenOn(null)}
                    className={`block rounded-xl px-4 py-3 text-lg ${active ? "bg-ink text-paper" : "hover:bg-mist"}`}
                  >
                    {link.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      )}
    </header>
  );
}

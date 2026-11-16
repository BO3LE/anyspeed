import type { ReactNode } from "react";

/** Page title on a highlighter block + a short lead paragraph. */
export function PageHeader({
  title,
  children,
  eyebrow,
}: {
  title: string;
  children?: ReactNode;
  eyebrow?: string;
}) {
  return (
    <header className="container-page pb-8 pt-10 md:pb-12 md:pt-16">
      {eyebrow && <p className="eyebrow mb-3 text-ink-soft">{eyebrow}</p>}
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:gap-10">
        <h1 className="text-4xl font-medium leading-[1.15] tracking-tight md:text-5xl">
          <span className="hl">{title}</span>
        </h1>
        {children && <div className="max-w-2xl text-lg leading-relaxed text-ink-soft">{children}</div>}
      </div>
    </header>
  );
}

export function SectionHeading({
  title,
  children,
  id,
  tone = "lime",
}: {
  title: string;
  children?: ReactNode;
  id?: string;
  tone?: "lime" | "ink";
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 md:mb-8 md:flex-row md:items-center md:gap-8">
      <h2 id={id} className="text-2xl font-medium leading-tight tracking-tight md:text-[2rem]">
        <span className={tone === "lime" ? "hl" : "hl-ink"}>{title}</span>
      </h2>
      {children && <div className="max-w-xl text-ink-soft">{children}</div>}
    </div>
  );
}

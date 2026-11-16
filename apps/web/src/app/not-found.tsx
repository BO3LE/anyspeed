import Link from "next/link";

export default function NotFound() {
  return (
    <div className="container-page py-20 md:py-28">
      <p className="eyebrow text-ink-soft">404</p>
      <h1 className="mt-3 text-4xl font-medium tracking-tight md:text-5xl">
        <span className="hl">No match</span> for this page.
      </h1>
      <p className="mt-4 max-w-xl text-lg text-ink-soft">
        Neither engine could find it. The link may be old or mistyped.
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Link href="/" className="btn btn-primary">
          Back to the start
        </Link>
        <Link href="/identify" className="btn btn-ghost">
          Identify a song
        </Link>
      </div>
    </div>
  );
}

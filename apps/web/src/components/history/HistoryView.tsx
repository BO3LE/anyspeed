"use client";

import Link from "next/link";
import { useState } from "react";
import { useServerHistory } from "@/lib/api/hooks";
import type { HistoryEngineSummary, HistoryItem } from "@/lib/api/types";
import { useClientId } from "@/lib/clientId";
import { formatDateTime, formatSeconds } from "@/lib/format";
import { clearLocalHistory, mergeHistory, useLocalHistory } from "@/lib/history";
import { formatSpeed } from "@/lib/speeds";
import { EngineGlyph, EngineLabel } from "../ui/EngineGlyph";
import { CheckIcon, CrossIcon, MinusIcon } from "../ui/Icons";
import { EmptyState, ErrorState, Spinner } from "../ui/States";

const SOURCE_LABEL = { mic: "Microphone", file: "File", speedlab: "Speed Lab" } as const;

function EngineCell({
  summary,
  truth,
}: {
  summary: HistoryEngineSummary;
  truth: HistoryItem["truth"];
}) {
  if (!summary.matched) {
    return (
      <span className="inline-flex items-center gap-2 text-ink-soft">
        <span className="grid size-6 flex-none place-items-center rounded-full border border-ink bg-paper text-ink">
          <MinusIcon size={12} />
        </span>
        Not found
      </span>
    );
  }
  const wrong = truth !== null && summary.track_id !== truth.track_id;
  return (
    <span className="inline-flex min-w-0 items-start gap-2">
      <span
        className={`mt-0.5 grid size-6 flex-none place-items-center rounded-full border border-ink text-paper ${wrong ? "bg-fail" : "bg-ok"}`}
      >
        {wrong ? <CrossIcon size={12} /> : <CheckIcon size={12} />}
      </span>
      <span className="min-w-0">
        <span className="block font-medium [overflow-wrap:anywhere]">{summary.title ?? "Untitled"}</span>
        <span className="block text-sm text-ink-soft [overflow-wrap:anywhere]">
          {summary.artist ?? "Unknown artist"}
          {truth ? (wrong ? " · wrong song" : " · correct") : ""}
        </span>
      </span>
    </span>
  );
}

function SpeedCell({ item }: { item: HistoryItem }) {
  // An estimate only means something for a match (see API_CONTRACT.md, "Pitch estimate").
  const est = item.peaknet.matched ? item.peaknet.speed : null;
  if (est === null && item.peaknet.matched && item.duration_s < 5) {
    return <span className="text-sm text-ink-soft">clip too short to estimate</span>;
  }
  return (
    <span className="num">
      {est !== null ? formatSpeed(est) : "—"}
      {item.truth && <span className="block text-xs text-ink-soft">true {formatSpeed(item.truth.speed)}</span>}
    </span>
  );
}

export function HistoryView() {
  const local = useLocalHistory();
  const clientId = useClientId();
  const [scope, setScope] = useState<"mine" | "everyone">("mine");
  const [confirming, setConfirming] = useState(false);

  const mine = useServerHistory(clientId, clientId !== null);
  const persistent = mine.data?.persistent === true;
  const everyone = useServerHistory(null, persistent && scope === "everyone");

  const showEveryone = persistent && scope === "everyone";
  const items = showEveryone
    ? (everyone.data?.items ?? [])
    : mergeHistory(local, persistent ? (mine.data?.items ?? []) : []);
  const loading = clientId === null || (showEveryone ? everyone.isLoading && !everyone.data : false);
  const serverDown = !!mine.error && !mine.data;

  return (
    <div className="container-page">
      <div className="mb-6 flex flex-wrap items-center gap-3">
        {persistent && (
          <div role="group" aria-label="Whose searches to show" className="flex gap-1 rounded-2xl border border-ink bg-paper p-1">
            {(["mine", "everyone"] as const).map((s) => (
              <button
                key={s}
                type="button"
                aria-pressed={scope === s}
                onClick={() => setScope(s)}
                className={`rounded-xl px-4 py-1.5 text-sm font-medium ${scope === s ? "bg-ink text-paper" : "hover:bg-mist"}`}
              >
                {s === "mine" ? "This browser" : "Everyone"}
              </button>
            ))}
          </div>
        )}
        <p role="status" className="flex items-center gap-2 text-ink-soft">
          {loading ? (
            <>
              <Spinner size={16} /> Loading…
            </>
          ) : (
            <>
              <strong className="num text-ink">{items.length}</strong> {items.length === 1 ? "search" : "searches"}
              {showEveryone ? " from all visitors (most recent)" : " from this browser"}
            </>
          )}
        </p>

        <div className="ml-auto flex flex-wrap items-center gap-2">
          {confirming ? (
            <>
              <span className="text-sm">Clear this browser&rsquo;s history?</span>
              <button
                type="button"
                className="btn btn-dark btn-sm"
                onClick={() => {
                  clearLocalHistory();
                  setConfirming(false);
                  setScope("mine");
                }}
              >
                Yes, clear it
              </button>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setConfirming(false)}>
                Keep it
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setConfirming(true)}
              disabled={local.length === 0 && (!persistent || (mine.data?.items.length ?? 0) === 0)}
            >
              Clear my history
            </button>
          )}
        </div>
      </div>

      {serverDown && !showEveryone && (
        <p className="mb-5 rounded-2xl border border-ink bg-peaknet-wash px-4 py-3 text-sm">
          The server&rsquo;s history could not be reached, so this list only shows what is saved in this browser.{" "}
          <button type="button" className="link" onClick={() => void mine.mutate()}>
            Try again
          </button>
        </p>
      )}

      {showEveryone && everyone.error && !everyone.data ? (
        <ErrorState error={everyone.error} onRetry={() => void everyone.mutate()} />
      ) : loading ? null : items.length === 0 ? (
        <EmptyState
          title={showEveryone ? "No searches yet" : "Nothing here yet"}
          action={
            <Link href="/identify" className="btn btn-primary">
              Identify a song
            </Link>
          }
        >
          {showEveryone
            ? "Nobody has run a search yet."
            : "Searches you run on the Identify page or in the Speed Lab are listed here."}
        </EmptyState>
      ) : (
        <>
          {/* Wide screens: table */}
          <div className="card hidden overflow-hidden lg:block">
            <table className="w-full border-collapse text-left">
              <thead className="border-b border-ink bg-mist text-sm">
                <tr>
                  <th scope="col" className="px-5 py-3 font-medium">When</th>
                  <th scope="col" className="px-3 py-3 font-medium">Clip</th>
                  <th scope="col" className="px-3 py-3 font-medium"><EngineLabel engine="classic" /></th>
                  <th scope="col" className="px-3 py-3 font-medium"><EngineLabel engine="peaknet" /></th>
                  <th scope="col" className="px-5 py-3 font-medium">Detected speed</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-b border-ink/10 align-top last:border-0">
                    <td className="num whitespace-nowrap px-5 py-3.5 text-sm">{formatDateTime(item.created_at)}</td>
                    <td className="px-3 py-3.5 text-sm">
                      <span className="block font-medium">{SOURCE_LABEL[item.source] ?? item.source}</span>
                      <span className="num text-ink-soft">{formatSeconds(item.duration_s)}</span>
                    </td>
                    <td className="max-w-[18rem] px-3 py-3.5"><EngineCell summary={item.classic} truth={item.truth} /></td>
                    <td className="max-w-[18rem] px-3 py-3.5"><EngineCell summary={item.peaknet} truth={item.truth} /></td>
                    <td className="px-5 py-3.5"><SpeedCell item={item} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Narrow screens: cards */}
          <ul className="grid gap-4 lg:hidden">
            {items.map((item) => (
              <li key={item.id} className="card p-5">
                <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                  <span className="num">{formatDateTime(item.created_at)}</span>
                  <span className="text-ink-soft">
                    {SOURCE_LABEL[item.source] ?? item.source} · <span className="num">{formatSeconds(item.duration_s)}</span>
                  </span>
                </div>
                <dl className="mt-4 grid gap-3">
                  {(["classic", "peaknet"] as const).map((engine) => (
                    <div key={engine} className="grid grid-cols-[6.75rem_minmax(0,1fr)] gap-2">
                      <dt className="text-sm font-semibold"><EngineLabel engine={engine} size={13} /></dt>
                      <dd><EngineCell summary={item[engine]} truth={item.truth} /></dd>
                    </div>
                  ))}
                  <div className="grid grid-cols-[6.75rem_minmax(0,1fr)] gap-2 border-t border-ink/10 pt-3">
                    <dt className="text-sm text-ink-soft">
                      <EngineGlyph engine="peaknet" size={11} className="mr-1 inline" />speed
                    </dt>
                    <dd><SpeedCell item={item} /></dd>
                  </div>
                </dl>
              </li>
            ))}
          </ul>
        </>
      )}

      <p className="mt-8 max-w-3xl text-sm text-ink-soft">
        Only results are kept, never audio. &ldquo;Clear my history&rdquo; removes the list from this browser and
        gives it a fresh anonymous id; results already saved on the server stay there without any link to you.
      </p>
    </div>
  );
}

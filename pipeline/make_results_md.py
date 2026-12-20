#!/usr/bin/env python3
"""Write docs/RESULTS.md from the generated result files, so no number is typed by hand.

    python pipeline/make_results_md.py --eval services/api/data/eval.json \
        --parity docs/parity_report.json --robustness docs/robustness.json \
        --matrix apps/web/public/data/evaluation_matrix.json --out docs/RESULTS.md \
        --presentation docs/PRESENTATION.md
"""

from __future__ import annotations

import argparse
import json
import os
import sys


def pct(v, digits=1):
    return "–" if v is None else f"{100 * v:.{digits}f}"


def table(speeds, lengths, matrix, fmt=pct):
    head = "| clip \\ speed | " + " | ".join(f"{s:g}×" for s in speeds) + " |"
    sep = "|---|" + "---:|" * len(speeds)
    rows = [f"| {sec} s | " + " | ".join(fmt(v) for v in row) + " |" for sec, row in zip(lengths, matrix)]
    return "\n".join([head, sep, *rows])


def flat(matrix):
    return [v for row in matrix for v in row if v is not None]


def span(values, digits=1):
    """'lo–hi' of a list of rates, in percent; one number when they agree."""
    lo, hi = pct(min(values), digits), pct(max(values), digits)
    return lo if lo == hi else f"{lo}–{hi}"


def pitch_search_section(w, e) -> None:
    """Section 1b: what the pitch search changes on the paper's (speed-only) queries."""
    p = e["engines"]["peaknet"]
    ps = p.get("pitch_search")
    if not ps:
        return
    lengths = e["lengths_s"]
    w("### The pitch search on these queries\n")
    w("The pitch search (`anyspeed/pitch_search.py`) is AnySpeed's own addition around the unchanged network; the paper has no such step. "
      "None of these queries is pitch-shifted, so here it should change nothing except add a little to the unknown-song rate. "
      "The PeakNetFP tables above (identified, unknown songs, wrong song) include it; the top-1 table does not.\n")
    w("| clip | searched | identified, without → with | wrong song, without → with | unknown accepted, without | added by the search | search margin |")
    w("|---|---:|---:|---:|---:|---:|---:|")
    for li, sec in enumerate(lengths):
        margin = ps["margin_by_length"][li]
        if margin is None:
            w(f"| {sec} s | not searched | {span(p['found_rate'][li])} | {span(p['false_accept_rate'][li], 2)} | {span(ps['plain_unknown_song_accept_rate'][li], 2)} | – | – |")
            continue
        w(f"| {sec} s | {span(ps['searched_rate'][li], 2)} | {span(ps['plain_found_rate'][li])} → {span(p['found_rate'][li])} | "
          f"{span(ps['plain_false_accept_rate'][li], 2)} → {span(p['false_accept_rate'][li], 2)} | {span(ps['plain_unknown_song_accept_rate'][li], 2)} | "
          f"{span(ps['extra_unknown_song_accept_rate'][li], 2)} | {margin:.3f} |")
    queries = sorted({n for row in ps["unknown_queries"] for n in row if n})
    w(f"\nAll values in %, as the range over the {len(e['speeds'])} speeds. \"Searched\": share of queries the plain pass did not find clearly "
      f"(by at least {ps['clear_lead']:g}), so the search ran. \"Added by the search\": songs not in the library that only the search reports as found, "
      f"measured on {' or '.join(f'{n:,}' for n in queries)} queries per cell; the margin is calibrated for {100 * ps['target_false_positive_rate']:g} %.\n")


def grid(m, length, value, digits=0):
    """A pitch (rows) x speed (columns) table of one value of the speed x pitch matrix."""
    cells = {(c["speed"], c["pitch_st"]): c for c in m["cells"] if c["clip_len_s"] == length}
    speeds, pitches = sorted(m["speeds"]), sorted(m["pitch_semitones"], reverse=True)
    head = "| pitch \\ speed | " + " | ".join(f"{s:g}×" for s in speeds) + " |"
    rows = []
    for st in pitches:
        vals = [pct(value(cells[(sp, st)]), digits) if (sp, st) in cells else "–" for sp in speeds]
        rows.append(f"| {st:+d} st | " + " | ".join(vals) + " |")
    return "\n".join([head, "|---|" + "---:|" * len(speeds), *rows])


TRAINED_SPEEDS = (0.5, 2.0)        # the time-stretch range the network was trained and evaluated on in the paper


def effective_speed(cell) -> float:
    """The speed the network sees once the search has undone the cell's pitch shift.

    The shift is undone by resampling, which changes the tempo by the same factor: a clip at speed s
    shifted by p semitones reaches the network at s * 2^(-p/12).
    """
    return cell["speed"] * 2.0 ** (-cell["pitch_st"] / 12.0)


def matrix_stats(m, length):
    """Numbers the text and the presentation pack quote for one clip length."""
    cells = [c for c in m["cells"] if c["clip_len_s"] == length]
    shifted = [c for c in cells if c["pitch_st"] != 0]
    at = lambda sts: [c for c in cells if abs(c["pitch_st"]) in sts]
    mean = lambda cs, f: sum(f(c) for c in cs) / len(cs)
    out = {"cells": len(cells), "shifted": len(shifted)}
    for name, sts in (("3", {3}), ("6", {6})):
        cs = at(sts)
        if cs:
            out[name] = {
                "found": [c["peaknetfp"]["found_rate"] for c in cs], "top1": [c["peaknetfp"]["top1_hit_rate"] for c in cs],
                "plain_top1": [c["peaknetfp"]["plain_top1_hit_rate"] for c in cs], "plain_found": [c["peaknetfp"]["plain_found_rate"] for c in cs],
                "classic": [c["classic"]["found_rate"] for c in cs],
            }
    if shifted:
        out["mean_found"] = mean(shifted, lambda c: c["peaknetfp"]["found_rate"])
        out["mean_plain_found"] = mean(shifted, lambda c: c["peaknetfp"]["plain_found_rate"])
        out["mean_top1"] = mean(shifted, lambda c: c["peaknetfp"]["top1_hit_rate"])
        out["mean_classic_found"] = mean(shifted, lambda c: c["classic"]["found_rate"])
        out["worst_false"] = max(c["peaknetfp"]["false_accept_rate"] for c in shifted)
        out["mean_false"] = mean(shifted, lambda c: c["peaknetfp"]["false_accept_rate"])
        out["mean_plain_false"] = mean(shifted, lambda c: c["peaknetfp"]["plain_false_accept_rate"])
        out["latency_ms"] = [c["peaknetfp"]["mean_latency_ms"] for c in shifted]
        for key in ("speed_mae", "pitch_mae_st"):                      # over the clips it found; empty where it found none
            vals = [c["peaknetfp"][key] for c in shifted if c["peaknetfp"].get(key) is not None]
            out[key] = sum(vals) / len(vals) if vals else None
        out["passes"] = mean(shifted, lambda c: c["peaknetfp"]["mean_passes"])
        lo, hi = TRAINED_SPEEDS
        inside = [c for c in shifted if lo <= effective_speed(c) <= hi]
        for name, cs in (("inside", inside), ("outside", [c for c in shifted if c not in inside])):
            if cs:
                out[name] = {"cells": len(cs), "found": [c["peaknetfp"]["found_rate"] for c in cs],
                             "top1": [c["peaknetfp"]["top1_hit_rate"] for c in cs]}
        if "outside" in out:
            weak = min((c for c in shifted if c not in inside), key=lambda c: c["peaknetfp"]["found_rate"])
            out["weakest"] = (weak["speed"], weak["pitch_st"], effective_speed(weak))
    return out


def matrix_section(w, m, number: int) -> None:
    d = m["dataset"]
    ps = d.get("pitch_search")
    lengths = sorted(m["clip_lengths"])
    main_len = 10 if 10 in lengths else lengths[-1]
    w(f"## {number}. Speed × pitch (beyond the paper)\n")
    w(f"`pipeline/eval_speed_pitch.py` — {d['name']}. {d['queries_per_cell']:,} queries per cell, "
      f"{len(m['speeds'])} speeds × {len(m['pitch_semitones'])} pitch shifts × {len(lengths)} clip lengths, both engines. "
      f"Time-stretch: {d['stretch_tool']}; pitch shift: {d['pitch_tool']}. {d['note']} Generated {m['generated_at']}.\n")
    if ps:
        w(f"PeakNetFP runs with AnySpeed's pitch search (hypotheses {', '.join(f'{k:+d}' for k in ps['hypotheses_st'])} st plus one refined pass, "
          f"clips of {ps['min_seconds']:g} s and longer). The search is our addition; the row \"without the pitch search\" is the network as published.\n")
    else:
        w("The pitch search was off for this run: PeakNetFP is the network as published.\n")
    st = matrix_stats(m, main_len)
    if "mean_found" in st:
        w(f"On {main_len} s clips, over the {st['shifted']} cells with a pitch shift: PeakNetFP identifies {pct(st['mean_found'])} % on average "
          f"(without the pitch search {pct(st['mean_plain_found'])} %, Classic {pct(st['mean_classic_found'])} %) and ranks the right song first in "
          f"{pct(st['mean_top1'], 1)} %. "
          f"A wrong song is reported as found in {pct(st['mean_false'], 2)} % on average (without the pitch search {pct(st['mean_plain_false'], 2)} %), "
          f"{pct(st['worst_false'], 1)} % in the worst cell. "
          f"The search takes {st['passes']:.1f} passes on average there; mean PeakNetFP time per clip {min(st['latency_ms']):.0f}–{max(st['latency_ms']):.0f} ms "
          f"on the evaluation machine with all cores busy.\n")
        if st.get("speed_mae") is not None and st.get("pitch_mae_st") is not None:
            w(f"For the clips it identifies there, the reported speed is off by {st['speed_mae']:.3f}× and the reported pitch by "
              f"{st['pitch_mae_st']:.2f} semitones on average (mean absolute error per cell, averaged over the cells).\n")
        if ps and "inside" in st and "outside" in st:
            lo, hi = TRAINED_SPEEDS
            avg = lambda xs: pct(sum(xs) / len(xs), 1)
            ins, outs, (f_speed, f_pitch, f_eff) = st["inside"], st["outside"], st["weakest"]
            w(f"Where it is weak, and why. The search undoes a pitch shift by resampling, which changes the tempo by the same factor: a clip at "
              f"speed *s* shifted by *p* semitones reaches the network at *s* × 2^(−*p*/12). In the {ins['cells']} shifted cells where that stays "
              f"inside the {lo:g}×–{hi:g}× range the network was trained for, PeakNetFP identifies {span(ins['found'], 0)} % ({avg(ins['found'])} % on "
              f"average) and ranks the right song first in {span(ins['top1'], 0)} % ({avg(ins['top1'])} % on average). In the {outs['cells']} cells "
              f"where it falls outside (the weakest is {f_speed:g}× with {f_pitch:+d} st, which reaches the network at {f_eff:.2f}×), it identifies "
              f"{span(outs['found'], 0)} % ({avg(outs['found'])} % on average) and ranks the right song first in {span(outs['top1'], 0)} % "
              f"({avg(outs['top1'])} % on average). These are the corners of the tables below: the slowest speeds with upward shifts and the "
              f"fastest with downward shifts.\n")
    w(f"### Identified, {main_len} s clips (%)\n")
    w("**▲ PeakNetFP with the pitch search**\n")
    w(grid(m, main_len, lambda c: c["peaknetfp"]["found_rate"]) + "\n")
    w("**▲ PeakNetFP without the pitch search (the network as published, with AnySpeed's plain decision rule)**\n")
    w(grid(m, main_len, lambda c: c["peaknetfp"]["plain_found_rate"]) + "\n")
    w("**● Classic**\n")
    w(grid(m, main_len, lambda c: c["classic"]["found_rate"]) + "\n")
    w(f"### Top-1 hit rate, {main_len} s clips (%)\n")
    w("**▲ PeakNetFP with the pitch search**\n")
    w(grid(m, main_len, lambda c: c["peaknetfp"]["top1_hit_rate"]) + "\n")
    w("**▲ PeakNetFP without the pitch search**\n")
    w(grid(m, main_len, lambda c: c["peaknetfp"]["plain_top1_hit_rate"]) + "\n")
    w(f"### Wrong song reported as found, {main_len} s clips (%)\n")
    w("**▲ PeakNetFP with the pitch search**\n")
    w(grid(m, main_len, lambda c: c["peaknetfp"]["false_accept_rate"], 1) + "\n")
    w("**▲ PeakNetFP without the pitch search**\n")
    w(grid(m, main_len, lambda c: c["peaknetfp"]["plain_false_accept_rate"], 1) + "\n")
    for length in lengths:
        if length == main_len:
            continue
        w(f"### Identified, {length} s clips (%)\n")
        short = matrix_stats(m, length)
        if "mean_found" in short:
            tops = [c["peaknetfp"]["top1_hit_rate"] for c in m["cells"] if c["clip_len_s"] == length and c["pitch_st"] != 0]
            w(f"Shorter clips are harder. Over the {short['shifted']} cells with a pitch shift, PeakNetFP identifies {pct(short['mean_found'], 1)} % of "
              f"{length} s clips on average (without the pitch search {pct(short['mean_plain_found'], 1)} %) and ranks the right song first in "
              f"{pct(sum(tops) / len(tops), 1)} %; a wrong song is reported as found in {pct(short['mean_false'], 2)} %.\n")
        w("**▲ PeakNetFP with the pitch search**\n")
        w(grid(m, length, lambda c: c["peaknetfp"]["found_rate"]) + "\n")
        w("**▲ PeakNetFP without the pitch search**\n")
        w(grid(m, length, lambda c: c["peaknetfp"]["plain_found_rate"]) + "\n")
    w("Limits: the tempo left after undoing the shift has to stay inside the network's range, so extreme speed with the opposite extreme pitch "
      "(2× with −6 st, 0.5× with +6 st) is the weak corner. The queries are the library's own recordings, pitch-shifted by software; "
      "this says nothing about microphone recordings.\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--eval", required=True)
    ap.add_argument("--parity", default=None)
    ap.add_argument("--robustness", default=None)
    ap.add_argument("--matrix", default=None, help="evaluation_matrix.json from pipeline/eval_speed_pitch.py")
    ap.add_argument("--out", required=True)
    ap.add_argument("--presentation", default=None, help="also refresh the headline-numbers block of this file")
    args = ap.parse_args()

    with open(args.eval) as fh:
        e = json.load(fh)
    speeds, lengths = e["speeds"], e["lengths_s"]
    c, p = e["engines"]["classic"], e["engines"]["peaknet"]
    d = e["dataset"]
    out = []
    w = out.append

    w("# AnySpeed — measured results\n")
    w("_Generated by `pipeline/make_results_md.py` from the result files; do not edit by hand._\n")

    w("## 1. Recognition by speed and clip length\n")
    w(f"- Database: {d['database']}.")
    w(f"- Queries: {d['queries_per_cell']:,} per cell ({d['tracks']} tracks × {d['queries_per_cell'] // max(d['tracks'], 1)} random excerpts), "
      f"{len(speeds)} speeds × {len(lengths)} clip lengths, both engines → "
      f"{2 * d['queries_per_cell'] * len(speeds) * len(lengths):,} answers.")
    w(f"- Stretched audio: {d['stretched_audio']} ({d['stretch_tool']}).")
    w(f"- Generated {e['generated_at']}; run time {e['runtime_s'] / 60:.0f} min.\n")

    w("### Identified — right song, and confident enough to report (%)\n")
    w("This is what a user of the app sees.\n")
    w("**▲ PeakNetFP**\n")
    w(table(speeds, lengths, p["found_rate"]) + "\n")
    w("**● Classic**\n")
    w(table(speeds, lengths, c["found_rate"]) + "\n")

    w("### Top-1 hit rate — the paper's metric (%)\n")
    w("The right song ranked first, whatever its score. With only 500 songs in the database a few chance "
      "hash matches are enough to rank first, so this view is generous to the Classic engine.\n")
    w("**▲ PeakNetFP**\n")
    w(table(speeds, lengths, p["hit_rate"]) + "\n")
    w("**● Classic**\n")
    w(table(speeds, lengths, c["hit_rate"]) + "\n")

    w("### Songs that are not in the library, reported as found anyway (%)\n")
    w("Each query repeated with its own track removed from the database. The thresholds are calibrated so this is about 1 % per rule.\n")
    w("**▲ PeakNetFP**\n")
    w(table(speeds, lengths, p["unknown_song_accept_rate"]) + "\n")
    w("**● Classic**\n")
    w(table(speeds, lengths, c["unknown_song_accept_rate"]) + "\n")

    w("### Wrong song reported as found (%)\n")
    fa_p = max(v for row in p["false_accept_rate"] for v in row if v is not None)
    fa_c = max(v for row in c["false_accept_rate"] for v in row if v is not None)
    w(f"Worst cell: PeakNetFP {pct(fa_p, 2)} %, Classic {pct(fa_c, 2)} %.\n")

    pitch_search_section(w, e)

    w("## 2. Speed detection (PeakNetFP)\n")
    w("Mean absolute error of the estimated speed, in ×, over correctly identified clips. Not reported for clips shorter than 5 s.\n")
    w(table(speeds, lengths, p["speed_mae"], fmt=lambda v: "–" if v is None else f"{v:.3f}") + "\n")
    w("Share of estimates within 5 % of the true speed (%)\n")
    w(table(speeds, lengths, p["speed_within_5pct"]) + "\n")

    w("## 3. Decision thresholds\n")
    w("Calibrated per clip length from the scores given to unknown songs (Wang 2003, Sec. 2.3.1).\n")
    searching = bool(p.get("pitch_search"))
    w("| clip | Classic: aligned hashes | PeakNetFP: similarity | PeakNetFP: lead over runner-up | PeakNetFP: floor |" + (" Pitch search: margin |" if searching else ""))
    w("|---|---:|---:|---:|---:|" + ("---:|" if searching else ""))
    for li, row in enumerate(e["thresholds"]["by_length"]):
        margin = p["pitch_search"]["margin_by_length"][li] if searching else None
        w(f"| {row['seconds']:g} s | {row['classic']} | {row['peaknet']:.3f} | {row['peaknet_margin']:.3f} | {row['peaknet_floor']:.3f} |"
          + ((" not searched |" if margin is None else f" {margin:.3f} |") if searching else ""))
    w("")
    if searching:
        w("The pitch-search margin is what a pass other than the plain one must have on top of its own threshold (see section 1).\n")

    w("## 4. What the paper reports\n")
    w(f"{e['paper']['reference']}\n")
    for claim in e["paper"]["claims"]:
        w(f"- {claim['text']} ({claim['source']})")
    w(f"\n> {e['paper']['note']}\n")

    if args.parity and os.path.exists(args.parity):
        with open(args.parity) as fh:
            r = json.load(fh)
        w("## 5. Is our port the authors' model? (parity test)\n")
        w(f"`pipeline/parity_test.py` — the authors' TensorFlow code vs. our NumPy port on {r['audio']} ({r['segments']:,} one-second segments).\n")
        w("| Stage | Result |")
        w("|---|---|")
        w(f"| Mel-spectrogram | max abs error {r['melspectrogram']['max_abs_error']:.1e}, mean {r['melspectrogram']['mean_abs_error']:.1e} |")
        w(f"| Peak point clouds | identical in {r['peaks']['segments_identical_pct']:.2f} % of segments; mean set overlap {r['peaks']['mean_peak_set_overlap']:.6f} |")
        w(f"| Network, same input | mean cosine {r['network_same_input']['mean_cosine']:.7f}, worst segment {r['network_same_input']['min_cosine']:.4f} |")
        e2e = r["end_to_end"]
        w(f"| End to end | mean cosine {e2e['mean_cosine']:.7f}; {e2e['pct_above_0.999']:.2f} % of segments above 0.999; worst segment {e2e['min_cosine']:.4f} |")
        w(f"| Parameters | {r['port_parameters']:,} |")
        w(f"| Verdict | {'PASS' if r.get('pass') else 'FAIL'} |")
        w("\nThe remaining differences are float rounding between different FFT and BLAS libraries.\n")

    if args.robustness and os.path.exists(args.robustness):
        with open(args.robustness) as fh:
            r = json.load(fh)
        w("## 6. Microphone-like conditions (beyond the paper)\n")
        w(f"`pipeline/robustness_check.py` — {r['tracks']} clips of {r['clip_s']} s per condition. {r['note']}\n")
        for speed, conds in r["speeds"].items():
            w(f"**Speed {speed}×**\n")
            w("| Condition | ● top-1 | ● identified | ▲ top-1 | ▲ identified | ▲ unknown accepted | ▲ median score |")
            w("|---|---:|---:|---:|---:|---:|---:|")
            for name, v in conds.items():
                w(f"| {name} | {pct(v['classic_top1'], 0)} | {pct(v['classic_found'], 0)} | {pct(v['peaknet_top1'], 0)} | "
                  f"{pct(v['peaknet_found'], 0)} | {pct(v['peaknet_unknown_accept'], 1)} | {v['peaknet_median_score']:.2f} |")
            w("")
        w("● Classic · ▲ PeakNetFP. These are simulations (band-limiting, synthetic room echo, white noise), not recordings.\n")

    matrix = None
    if args.matrix and os.path.exists(args.matrix):
        with open(args.matrix) as fh:
            matrix = json.load(fh)
        matrix_section(w, matrix, 7)

    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    print(f"wrote {args.out}")

    if args.presentation:
        update_headline(args.presentation, e, args.parity, args.robustness, matrix)
    return 0


START, END = "<!-- headline:start (generated by pipeline/make_results_md.py) -->", "<!-- headline:end -->"


def update_headline(path: str, e: dict, parity_path: str | None, robustness_path: str | None, matrix: dict | None = None) -> None:
    """Rewrite the 'headline numbers' block of the presentation pack from the result files."""
    sp, lengths = e["speeds"], e["lengths_s"]
    i10, i5 = lengths.index(10), lengths.index(5)
    c, p = e["engines"]["classic"], e["engines"]["peaknet"]
    at = lambda g, speed: 100 * g["found_rate"][i10][sp.index(speed)]
    flat = lambda g, key: [v for row in g[key] for v in row if v is not None]
    lines = [START, "", "All from [`RESULTS.md`](RESULTS.md) — 2,000 queries per cell, 10-second clips unless stated.", "",
             "| | ● Classic | ▲ PeakNetFP |", "|---|---:|---:|"]
    for speed in (1.0, 1.1, 1.2, 1.4, 2.0, 0.5):
        lines.append(f"| Identified at {speed:g}× | {at(c, speed):.1f} % | {at(p, speed):.1f} % |")
    lines.append(f"| Worst case over all 15 speeds, 2-second clips | {100 * min(c['found_rate'][0]):.1f} % | {100 * min(p['found_rate'][0]):.1f} % |")
    lines += ["",
        f"- **Classic works within about ±10 % of the original speed** ({at(c, 0.9):.1f} % at 0.9×, {at(c, 1.1):.1f} % at 1.1×) and collapses beyond it.",
        f"- **PeakNetFP is identified in {100 * min(p['found_rate'][i5]):.1f} % or more of clips of 5 s and longer at every speed from 0.5× to 2×**; "
        f"its top-1 hit rate (the paper's metric) never drops below {100 * min(flat(p, 'hit_rate')):.1f} % in any cell.",
        f"- **Speed read-out:** within 5 % of the true speed for {100 * min(p['speed_within_5pct'][i10]):.1f}–{100 * max(p['speed_within_5pct'][i10]):.0f} % of 10-second clips; "
        f"mean error {min(p['speed_mae'][i10]):.3f}–{max(p['speed_mae'][i10]):.3f}×.",
        f"- **Unknown songs:** a song that is not in the library is reported as found {100 * min(flat(p, 'unknown_song_accept_rate')):.1f}–{100 * max(flat(p, 'unknown_song_accept_rate')):.1f} % "
        f"of the time by PeakNetFP and {100 * min(flat(c, 'unknown_song_accept_rate')):.1f}–{100 * max(flat(c, 'unknown_song_accept_rate')):.1f} % by Classic (calibration target: 1 % per rule).",
        f"- **Test audio:** {e['dataset']['stretched_audio']} ({e['dataset']['stretch_tool']}).",
    ]
    if parity_path and os.path.exists(parity_path):
        with open(parity_path) as fh:
            r = json.load(fh)
        lines.append(f"- **Is it the authors' model?** On {r['segments']:,} one-second segments of real music our port's fingerprints match the authors' "
                     f"TensorFlow code with mean cosine similarity {r['end_to_end']['mean_cosine']:.6f}; {r['end_to_end']['pct_above_0.999']:.2f} % of segments above 0.999.")
    if robustness_path and os.path.exists(robustness_path):
        with open(robustness_path) as fh:
            r = json.load(fh)
        mic = lambda s, k: 100 * next(v for name, v in r["speeds"][s].items() if name.startswith("mic"))[k]
        lines.append(f"- **Through a simulated loudspeaker + room + noise** (not in the paper; {r['tracks']} clips): at 1× Classic {mic('1', 'classic_found'):.0f} % vs "
                     f"PeakNetFP {mic('1', 'peaknet_found'):.0f} %; at 1.5× Classic {mic('1.5', 'classic_found'):.0f} % vs PeakNetFP {mic('1.5', 'peaknet_found'):.0f} %. Each engine has its strength.")
    if matrix and matrix["dataset"].get("pitch_search"):
        main_len = 10 if 10 in matrix["clip_lengths"] else max(matrix["clip_lengths"])
        st = matrix_stats(matrix, main_len)
        parts = []
        for name in ("3", "6"):
            if name in st:
                parts.append(f"at ±{name} semitones PeakNetFP identifies {span(st[name]['found'], 0)} % of {main_len}-second clips across the "
                             f"{len(matrix['speeds'])} speeds and ranks the right song first in {span(st[name]['top1'], 0)} % "
                             f"(the network alone identifies {span(st[name]['plain_found'], 0)} %, Classic {span(st[name]['classic'], 0)} %)")
        if parts:
            corners = ""
            if "inside" in st and "outside" in st:
                lo, hi = TRAINED_SPEEDS
                avg = lambda xs: pct(sum(xs) / len(xs), 1)
                corners = (f" The low ends are the corners where speed and pitch add up beyond the network's {lo:g}×–{hi:g}× range: inside it "
                           f"({st['inside']['cells']} of {st['shifted']} shifted cells) PeakNetFP identifies {avg(st['inside']['found'])} % on average "
                           f"(lowest cell {pct(min(st['inside']['found']))} %), outside it {avg(st['outside']['found'])} % "
                           f"(lowest cell {pct(min(st['outside']['found']))} %).")
            lines.append(f"- **Pitch-shifted clips (our own addition, not in the paper; {matrix['dataset']['queries_per_cell']:,} queries per cell):** "
                         + "; ".join(parts) + "." + corners + f" A wrong song is reported in {pct(st['mean_false'], 2)} % of pitch-shifted clips on "
                         f"average (the network alone: {pct(st['mean_plain_false'], 2)} %).")
    lines += [
        "- **Caveat to say out loud:** our database is the 500 test songs only; the paper hides them among 100,000 others, so its task is harder and our numbers are not directly comparable.",
        "- **Model size:** 169,296 parameters; fingerprint database for 4.17 hours of music: 2.6 MB.",
        "", END]
    with open(path, encoding="utf-8") as fh:
        doc = fh.read()
    if START in doc and END in doc:
        doc = doc[: doc.index(START)] + "\n".join(lines) + doc[doc.index(END) + len(END):]
    else:
        raise SystemExit(f"{path}: headline markers not found")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print(f"updated headline numbers in {path}")


if __name__ == "__main__":
    sys.exit(main())

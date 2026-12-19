import { existsSync } from "node:fs";
import path from "node:path";
import type { Metadata } from "next";
import { EvalDashboard } from "@/components/eval/EvalDashboard";
import { SpeedPitchEval } from "@/components/eval/SpeedPitchEval";
import { PageHeader } from "@/components/ui/PageHeader";

export const metadata: Metadata = {
  title: "Evaluation",
  description:
    "How often each engine names the right song at 15 playback speeds from 0.5× to 2× and five clip lengths, measured the way the PeakNetFP paper does.",
};

/**
 * The speed × pitch benchmark file is written by `pipeline/eval_speed_pitch.py`.
 * This page is prerendered, so the check runs once at build time: without the
 * file the section is not part of the page at all (and the browser never asks for it).
 */
const HAS_SPEED_PITCH_MATRIX = existsSync(path.join(process.cwd(), "public", "data", "evaluation_matrix.json"));

export default function EvaluationPage() {
  return (
    <>
      <PageHeader title="Evaluation">
        The paper&rsquo;s test, run on our library: 15 speeds from 0.5× to 2×, five clip lengths, both engines on
        the same queries.
      </PageHeader>
      <div className="container-page">
        <EvalDashboard />
        {HAS_SPEED_PITCH_MATRIX && <SpeedPitchEval />}
      </div>
    </>
  );
}

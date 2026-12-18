import type { Metadata } from "next";
import { EvalDashboard } from "@/components/eval/EvalDashboard";
import { SpeedPitchEval } from "@/components/eval/SpeedPitchEval";
import { PageHeader } from "@/components/ui/PageHeader";

export const metadata: Metadata = {
  title: "Evaluation",
  description:
    "How often each engine names the right song at 15 playback speeds from 0.5× to 2× and five clip lengths, measured the way the PeakNetFP paper does.",
};

export default function EvaluationPage() {
  return (
    <>
      <PageHeader title="Evaluation">
        The paper&rsquo;s test, run on our library: 15 speeds from 0.5× to 2×, five clip lengths, both engines on
        the same queries.
      </PageHeader>
      <div className="container-page">
        <EvalDashboard />
        <SpeedPitchEval />
      </div>
    </>
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { StageExperience } from "@/components/stage/StageExperience";
import { PageHeader } from "@/components/ui/PageHeader";
import { LoadingBlock } from "@/components/ui/States";

export const metadata: Metadata = {
  title: "Stage",
  description:
    "Four invented singing personas as stylised 3D characters. Pick one and play a sample performance: the mouth follows the audio, the face follows the melody.",
};

export default function StagePage() {
  return (
    <>
      <PageHeader title="Stage" eyebrow="Persona studio · preview">
        Four invented performers, each with a look and a manner of its own. Choose one and play a sample: the mouth follows the
        sound, and the face follows the melody.
      </PageHeader>
      <Suspense fallback={<div className="container-page"><LoadingBlock label="Setting the stage…" className="min-h-80" /></div>}>
        <StageExperience />
      </Suspense>
    </>
  );
}

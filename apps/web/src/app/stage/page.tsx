import type { Metadata } from "next";
import { Suspense } from "react";
import { StageExperience } from "@/components/stage/StageExperience";
import { PageHeader } from "@/components/ui/PageHeader";
import { LoadingBlock } from "@/components/ui/States";

export const metadata: Metadata = {
  title: "Stage",
  description:
    "Four invented singing personas as stylised 3D characters. Pick one, pick a song and a maqam, and play: the mouth follows the audio, the face follows the melody.",
};

export default function StagePage() {
  return (
    <>
      <PageHeader title="Stage" eyebrow="Personas · maqam">
        Four invented performers, each with a look and a manner of its own. Choose one, choose a song, and hear it as sung or
        retuned to a maqam: the mouth follows the sound, and the face follows the melody.
      </PageHeader>
      <Suspense fallback={<div className="container-page"><LoadingBlock label="Setting the stage…" className="min-h-80" /></div>}>
        <StageExperience />
      </Suspense>
    </>
  );
}

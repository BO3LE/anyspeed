import type { Metadata } from "next";
import { Suspense } from "react";
import { SpeedLab } from "@/components/speed/SpeedLab";
import { PageHeader } from "@/components/ui/PageHeader";
import { LoadingBlock } from "@/components/ui/States";

export const metadata: Metadata = {
  title: "Speed Lab",
  description:
    "Pick a song, time-stretch it anywhere from 0.5× to 2×, shift its pitch by up to six semitones if you like, and see which engine still recognises it. Includes a sweep over the PeakNetFP paper's 15 speeds.",
};

export default function SpeedLabPage() {
  return (
    <>
      <PageHeader title="Speed Lab">
        Take a song from the library, play it faster or slower, and watch what happens to each engine. This is
        the experiment from the PeakNetFP paper, hands-on.
      </PageHeader>
      <Suspense fallback={<div className="container-page"><LoadingBlock label="Loading the lab…" className="min-h-80" /></div>}>
        <SpeedLab />
      </Suspense>
    </>
  );
}

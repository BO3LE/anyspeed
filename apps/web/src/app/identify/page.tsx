import type { Metadata } from "next";
import { IdentifyFlow } from "@/components/identify/IdentifyFlow";
import { PageHeader } from "@/components/ui/PageHeader";

export const metadata: Metadata = {
  title: "Identify a song",
  description:
    "Record about 10 seconds with your microphone or upload a file. AnySpeed runs a classic Shazam-style matcher and PeakNetFP on the same clip and shows both results side by side.",
};

export default function IdentifyPage() {
  return (
    <>
      <PageHeader title="Identify a song">
        Play music near your microphone or drop in a file. Both engines get the same clip, and you see what each
        one made of it — including the speed it was played at.
      </PageHeader>
      <IdentifyFlow />
    </>
  );
}

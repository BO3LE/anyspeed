import type { Metadata } from "next";
import { HistoryView } from "@/components/history/HistoryView";
import { PageHeader } from "@/components/ui/PageHeader";

export const metadata: Metadata = {
  title: "History",
  description: "Every search made from this browser: what each engine answered and the speed PeakNetFP detected.",
};

export default function HistoryPage() {
  return (
    <>
      <PageHeader title="History">
        Every search made from this browser, newest first — what each engine answered, and the speed PeakNetFP
        read off the clip.
      </PageHeader>
      <HistoryView />
    </>
  );
}

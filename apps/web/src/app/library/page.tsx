import type { Metadata } from "next";
import { LibraryBrowser } from "@/components/library/LibraryBrowser";
import { PageHeader } from "@/components/ui/PageHeader";

export const metadata: Metadata = {
  title: "Library",
  description:
    "Every song AnySpeed can recognise: Creative Commons tracks from the Free Music Archive, with previews, licenses and attribution links.",
};

export default function LibraryPage() {
  return (
    <>
      <PageHeader title="Library">
        Every song the engines know. They are Creative Commons tracks from the Free Music Archive — each one
        lists its license and links back to its page.
      </PageHeader>
      <LibraryBrowser />
    </>
  );
}

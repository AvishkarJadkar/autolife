import type { Metadata } from "next";
import { Suspense } from "react";
import { JournalView } from "@/features/journal/journal-view";

export const metadata: Metadata = { title: "Journal" };

export default function Page() {
  return (
    <Suspense>
      <JournalView />
    </Suspense>
  );
}

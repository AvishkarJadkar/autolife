import type { Metadata } from "next";
import { Suspense } from "react";
import { AutomationsView } from "@/features/automations/automations-view";

export const metadata: Metadata = { title: "Automations" };

export default function Page() {
  return (
    <Suspense>
      <AutomationsView />
    </Suspense>
  );
}

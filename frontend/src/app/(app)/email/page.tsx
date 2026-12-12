import type { Metadata } from "next";
import { ModulePlaceholder } from "@/components/common/module-placeholder";

export const metadata: Metadata = { title: "Email" };

export default function Page() {
  return (
    <ModulePlaceholder
      href="/email"
      points={[
        "Gmail inbox, search and thread summaries",
        "Find messages that need a reply",
        "Drafts you approve before sending",
      ]}
    />
  );
}

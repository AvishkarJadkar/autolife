import type { Metadata } from "next";
import { ModulePlaceholder } from "@/components/common/module-placeholder";

export const metadata: Metadata = { title: "Automations" };

export default function Page() {
  return (
    <ModulePlaceholder
      href="/automations"
      points={[
        "Daily planning and weekly review workflows",
        "Step-by-step run history",
        "Approval gates for consequential actions",
      ]}
    />
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { EmailView } from "@/features/email/email-view";

export const metadata: Metadata = { title: "Email" };

export default function Page() {
  return (
    <Suspense>
      <EmailView />
    </Suspense>
  );
}

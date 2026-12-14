import type { Metadata } from "next";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Landing } from "@/features/landing/landing";

const SESSION_COOKIE = "autolife_session";

export const metadata: Metadata = {
  title: { absolute: "Autolife · Your personal AI chief of staff" },
  description:
    "Tasks, calendar, email, reminders, journal and goals in one place, with an AI assistant that plans your day and gets things done with your approval.",
};

/** Signed-in visitors go to their Home; everyone else sees the landing page. */
export default async function Root() {
  if ((await cookies()).has(SESSION_COOKIE)) redirect("/home");
  return <Landing />;
}

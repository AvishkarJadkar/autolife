import type { ActivityItem } from "@/types";

/** Readable text for an activity log entry, e.g. "Created task “Pay rent”". */
type Describe = (d: Record<string, unknown>) => string;

const quote = (v: unknown) => (typeof v === "string" && v ? ` “${v}”` : "");

const AUTOMATION_NAMES: Record<string, string> = {
  weekly_review: "Weekly review",
  daily_planning: "Daily planning",
  email_followup: "Email follow-up",
  goal_planning: "Goal planning",
};
const automation = (d: Record<string, unknown>) => AUTOMATION_NAMES[String(d.kind)] ?? "automation";

const MODE_NAMES: Record<string, string> = { auto: "Automatic", ask: "Ask me", off: "Off" };

const ACTIONS: Record<string, string | Describe> = {
  "auth.signup": "Created the account",
  "auth.login": "Signed in",
  "auth.login_failed": "Failed sign-in attempt",
  "auth.logout": "Signed out",
  "auth.password_changed": "Changed the password",
  "auth.session_revoked": "Signed out a session",
  "auth.other_sessions_revoked": "Signed out all other sessions",
  "profile.updated": "Updated the profile",
  "preferences.updated": "Updated preferences",
  "onboarding.completed": "Finished onboarding",
  "account.exported": "Downloaded a copy of your data",
  "account.verification_sent": "Sent an email address confirmation link",
  "account.email_verified": "Confirmed your email address",
  "task.created": (d) => `Created task${quote(d.title)}`,
  "task.completed": (d) => `Completed task${quote(d.title)}`,
  "task.deleted": (d) => `Deleted task${quote(d.title)}`,
  "reminder.created": (d) => `Set reminder${quote(d.title)}`,
  "reminder.completed": (d) => `Completed reminder${quote(d.title)}`,
  "reminder.snoozed": "Snoozed a reminder",
  "reminder.deleted": (d) => `Deleted reminder${quote(d.title)}`,
  "event.created": (d) => `Added event${quote(d.title)}`,
  "event.updated": "Changed an event",
  "event.deleted": (d) => `Deleted event${quote(d.title)}`,
  "event.occurrence_removed": "Removed one occurrence of an event",
  "calendar.synced": "Synced Google Calendar",
  "journal.created": "Wrote a journal entry",
  "journal.deleted": "Deleted a journal entry",
  "goal.created": (d) => `Created goal${quote(d.title)}`,
  "goal.completed": (d) => `Completed goal${quote(d.title)}`,
  "goal.archived": (d) => `Archived goal${quote(d.title)}`,
  "goal.active": (d) => `Reopened goal${quote(d.title)}`,
  "goal.deleted": (d) => `Deleted goal${quote(d.title)}`,
  "habit.created": (d) => `Created habit${quote(d.title)}`,
  "habit.deleted": (d) => `Deleted habit${quote(d.title)}`,
  "memory.created": "Saved a memory",
  "memory.proposed": "Suggested a memory",
  "memory.confirmed": "Confirmed a memory",
  "memory.updated": "Edited a memory",
  "memory.deleted": "Deleted a memory",
  "memory.cleared": (d) => `Cleared all memories${typeof d.count === "number" ? ` (${d.count})` : ""}`,
  "email.sent": "Sent an email",
  "approval.executed": (d) => `Approved${quote(d.title)}`,
  "approval.failed": (d) => `Approved${quote(d.title)}, but it failed`,
  "approval.rejected": (d) => `Declined${quote(d.title)}`,
  "automation.updated": (d) => `Changed the ${automation(d)} schedule`,
  "automation.run_started": (d) => `Started ${automation(d)}`,
  "automation.run_cancelled": (d) => `Cancelled ${automation(d)}`,
  "automation.questions_answered": (d) => `Answered ${automation(d)}'s questions`,
  "automation.questions_skipped": (d) => `Skipped ${automation(d)}'s questions`,
  "integration.connected": "Connected Google",
  "integration.disconnected": "Disconnected Google",
  "conversation.deleted": "Deleted a conversation",
  "ai.model_saved": (d) => `Set the AI model${typeof d.model === "string" ? ` to ${d.model}` : ""}`,
  "ai.model_removed": "Removed the AI model",
  "permission.changed": (d) =>
    `Set “${String(d.label ?? d.tool)}” to ${MODE_NAMES[String(d.to)] ?? String(d.to)}`,
  "permission.reset": "Reset all permissions to their defaults",
};

export function describeActivity(a: Pick<ActivityItem, "action" | "data">): string {
  const entry = ACTIONS[a.action];
  if (typeof entry === "function") return entry(a.data as Record<string, unknown>);
  if (entry) return entry;
  const [area, verb] = a.action.split(".");
  return `${(verb ?? area).replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())}${verb ? ` (${area})` : ""}`;
}

export function isWarning(action: string): boolean {
  return action === "auth.login_failed" || action === "approval.failed";
}

export const ACTOR_LABELS: Record<string, string> = {
  user: "You",
  assistant: "Assistant",
  system: "Autolife",
};

"use client";

import { Check, CircleAlert, Clock, Loader2 } from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import type { ToolExecution } from "@/types";

const LABELS: Record<string, string> = {
  get_today_overview: "Checking today",
  get_planning_context: "Reviewing your day",
  propose_schedule: "Drafting a plan",
  get_weekly_review: "Reviewing your week",
  search_tasks: "Searching tasks",
  create_task: "Creating a task",
  update_task: "Updating a task",
  complete_task: "Completing a task",
  delete_task: "Deleting a task",
  list_reminders: "Checking reminders",
  create_reminder: "Setting a reminder",
  list_calendar_events: "Checking your calendar",
  find_free_time: "Finding free time",
  create_calendar_event: "Adding an event",
  update_calendar_event: "Changing an event",
  delete_calendar_event: "Deleting an event",
  search_journal: "Searching your journal",
  create_journal_entry: "Writing a journal entry",
  list_goals: "Checking goals",
  create_goal: "Creating a goal",
  log_habit: "Logging a habit",
  search_memory: "Searching memory",
  save_memory: "Saving to memory",
};

export function ToolChip({ execution, pending }: { execution?: ToolExecution; pending?: string }) {
  if (pending || !execution) {
    return (
      <span className="text-muted-foreground ring-hairline inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs ring-1">
        <Loader2 className="size-3 animate-spin" />
        {LABELS[pending ?? ""] ?? "Working"}…
      </span>
    );
  }
  const { status } = execution;
  const ok = status === "succeeded";
  const waiting = status === "approval_required";
  const Icon = ok ? Check : waiting ? Clock : CircleAlert;
  const text = ok || waiting ? execution.summary : execution.error ?? execution.summary ?? "Failed";
  const chip = (
    <span
      title={text ?? undefined}
      className={cn(
        "inline-flex max-w-full items-center gap-1.5 rounded-full px-2.5 py-1 text-xs ring-1 transition-colors",
        ok && "text-muted-foreground ring-hairline [&>svg]:text-success",
        waiting && "ring-warning/50 text-warning-ink",
        !ok && !waiting && "ring-destructive/30 text-destructive",
      )}
    >
      <Icon className="size-3 shrink-0" />
      <span className="truncate">
        {!ok && !waiting ? `${LABELS[execution.tool_name] ?? execution.tool_name} failed: ${text}` : text}
      </span>
    </span>
  );
  return ok && execution.link ? (
    <Link href={execution.link} className="hover:[&>span]:text-foreground max-w-full">
      {chip}
    </Link>
  ) : (
    chip
  );
}

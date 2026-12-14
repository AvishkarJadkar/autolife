"use client";

import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUp,
  BellRing,
  CalendarPlus,
  Check,
  Command as CommandIcon,
  Flame,
  ListPlus,
  NotebookPen,
  RefreshCw,
  Repeat,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { ErrorState } from "@/components/common/empty-state";
import { Kbd } from "@/components/common/kbd";
import { Page } from "@/components/common/page";
import { useCommandMenu } from "@/components/shell/command-menu";
import { PRIMARY_NAV } from "@/components/shell/nav";
import { useCurrentUser } from "@/components/shell/user-context";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { useAssistantStatus, useBriefing, useRefreshBriefing } from "@/features/assistant/api";
import { EventDialog, type EventDialogState } from "@/features/calendar/event-dialog";
import { EVENT_SWATCH } from "@/features/calendar/colors";
import { useToggleHabitDay } from "@/features/goals/api";
import { ReminderDialog, type ReminderDialogState } from "@/features/reminders/reminder-dialog";
import { useCompleteTask, useReopenTask } from "@/features/tasks/api";
import { TaskEditor, type EditorState } from "@/features/tasks/task-editor";
import { TaskRow } from "@/features/tasks/task-row";
import { useNow } from "@/hooks/use-now";
import { api } from "@/lib/api";
import { formatInstant, relativeInstant } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { formatClock, formatDuration, formatLongDate, greetingFor, timeToMinutes, zonedParts } from "@/lib/time";
import { cn } from "@/lib/utils";
import type { Task, TodayOverview } from "@/types";
import { useAutoCalendarSync } from "@/features/integrations/api";

const PRIORITY_ORDER = { critical: 0, high: 1, medium: 2, low: 3 } as const;

export function useToday() {
  return useQuery({ queryKey: ["today"], queryFn: () => api<TodayOverview>("/today"), refetchInterval: 5 * 60_000 });
}

export function HomeDashboard() {
  const user = useCurrentUser();
  useAutoCalendarSync();
  const now = useNow();
  const tz = user.profile.timezone;
  const fmt = user.preferences.time_format;
  const local = zonedParts(tz, now);
  const firstName = user.profile.display_name.split(" ")[0];
  const today = useToday();
  const [taskEditor, setTaskEditor] = useState<EditorState>(null);
  const [eventDialog, setEventDialog] = useState<EventDialogState>(null);
  const [reminderDialog, setReminderDialog] = useState<ReminderDialogState>(null);

  return (
    <Page className="max-w-6xl">
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-muted-foreground text-sm">{formatLongDate(tz, now)}</p>
          <h1 className="mt-1 text-[26px] font-semibold">
            {greetingFor(local.hour)}, {firstName}
          </h1>
        </div>
        <p className="text-muted-foreground text-2xl font-medium tabular-nums">{formatClock(tz, fmt, now)}</p>
      </header>

      {today.isError ? (
        <ErrorState message={errorMessage(today.error)} onRetry={() => today.refetch()} />
      ) : (
        <>
          <Briefing data={today.data} workEnd={user.profile.work_end} nowMinutes={local.hour * 60 + local.minute} />
          <AskBar />

          <div className="mt-6 grid gap-5 lg:grid-cols-[1.35fr_1fr]">
            <div className="grid content-start gap-5">
              <Panel
                title="Schedule"
                href="/calendar?view=day"
                action={{ label: "Add event", onClick: () => setEventDialog({ mode: "create", day: today.data?.date ?? "" }) }}
              >
                {!today.data ? (
                  <Lines n={3} />
                ) : today.data.events.length === 0 ? (
                  <Empty>Nothing on the calendar today.</Empty>
                ) : (
                  <ul className="grid gap-0.5">
                    {today.data.events.map((e) => {
                      const past = new Date(e.end) < now;
                      const live = new Date(e.start) <= now && !past;
                      return (
                        <li key={`${e.event_id}-${e.start}`}>
                          <button
                            type="button"
                            onClick={() => setEventDialog({ mode: "edit", eventId: e.event_id, occurrenceStart: e.is_recurring ? e.start : undefined })}
                            className={cn("hover:bg-muted/60 flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left", past && "opacity-50")}
                          >
                            <span className={cn("h-8 w-1 shrink-0 rounded-full", EVENT_SWATCH[e.color] ?? EVENT_SWATCH.default)} />
                            <span className="text-muted-foreground w-24 shrink-0 text-xs tabular-nums">
                              {e.all_day ? "All day" : `${formatInstant(e.start, tz, fmt)} – ${formatInstant(e.end, tz, fmt)}`}
                            </span>
                            <span className="min-w-0 flex-1">
                              <span className="flex items-center gap-1.5 truncate text-sm">
                                {e.title}
                                {e.is_recurring && <Repeat className="text-muted-foreground size-3" />}
                              </span>
                              {e.location && <span className="text-muted-foreground block truncate text-xs">{e.location}</span>}
                            </span>
                            {live && <span className="rounded-full bg-red-500/10 px-1.5 py-0.5 text-[10px] font-medium text-red-600 dark:text-red-400">Now</span>}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </Panel>

              <Panel
                title="Priority tasks"
                href="/tasks"
                action={{ label: "Add task", onClick: () => setTaskEditor({ mode: "create", defaults: { due_date: today.data?.date } }) }}
              >
                {!today.data ? <Lines n={4} /> : <PriorityTasks tasks={today.data.tasks} date={today.data.date} onOpen={(t) => setTaskEditor({ mode: "edit", task: t })} />}
              </Panel>
            </div>

            <div className="grid content-start gap-5">
              <Panel title="Reminders" href="/reminders" action={{ label: "Set reminder", onClick: () => setReminderDialog({ mode: "create" }) }}>
                {!today.data ? (
                  <Lines n={2} />
                ) : (
                  <>
                    {today.data.reminders_needing_attention > 0 && (
                      <Link
                        href="/reminders?view=attention"
                        className="mb-2 flex items-center justify-between rounded-lg bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-300"
                      >
                        {today.data.reminders_needing_attention} waiting for you to mark done
                        <ArrowRight className="size-3.5" />
                      </Link>
                    )}
                    {today.data.reminders.length === 0 ? (
                      <Empty>No reminders in the next 24 hours.</Empty>
                    ) : (
                      <ul className="grid gap-1">
                        {today.data.reminders.map((r) => (
                          <li key={r.id} className="flex items-center gap-2.5 px-1 py-1 text-sm">
                            <BellRing className="text-muted-foreground size-3.5 shrink-0" />
                            <span className="min-w-0 flex-1 truncate">{r.title}</span>
                            <span className="text-muted-foreground shrink-0 text-xs">{r.next_fire_at && relativeInstant(r.next_fire_at, tz, fmt, now)}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
              </Panel>

              <HabitsPanel data={today.data} />

              {today.data && today.data.goals.length > 0 && (
                <Panel title="Goals" href="/goals">
                  <ul className="grid gap-3">
                    {today.data.goals.map((g) => (
                      <li key={g.id} className="grid gap-1.5">
                        <div className="flex justify-between gap-2 text-sm">
                          <span className="truncate">{g.title}</span>
                          <span className="text-muted-foreground text-xs tabular-nums">{g.progress}%</span>
                        </div>
                        <Progress value={g.progress} aria-label={`${g.title}: ${g.progress}%`} />
                      </li>
                    ))}
                  </ul>
                </Panel>
              )}
            </div>
          </div>

          <QuickActions
            journaled={!!today.data?.journaled_today}
            onTask={() => setTaskEditor({ mode: "create", defaults: { due_date: today.data?.date } })}
            onEvent={() => setEventDialog({ mode: "create", day: today.data?.date ?? "" })}
            onReminder={() => setReminderDialog({ mode: "create" })}
          />
        </>
      )}

      <TaskEditor state={taskEditor} onClose={() => setTaskEditor(null)} />
      <EventDialog state={eventDialog} onClose={() => setEventDialog(null)} />
      <ReminderDialog state={reminderDialog} onClose={() => setReminderDialog(null)} />
    </Page>
  );
}

function Briefing({ data, workEnd, nowMinutes }: { data?: TodayOverview; workEnd: string | null; nowMinutes: number }) {
  if (!data) return <Skeleton className="h-16 rounded-xl" />;
  const upcoming = data.events.filter((e) => !e.all_day && new Date(e.start) > new Date());
  const overdue = data.task_counts.overdue;
  const due = data.tasks.length - data.tasks.filter((t) => t.is_overdue).length;
  const parts: string[] = [];
  parts.push(
    upcoming.length
      ? `${upcoming.length} more ${upcoming.length === 1 ? "event" : "events"} today`
      : data.events.length
        ? "No more events today"
        : "A clear calendar today",
  );
  parts.push(due ? `${due} ${due === 1 ? "task" : "tasks"} due` : "no tasks due");
  if (overdue) parts.push(`${overdue} overdue`);
  const end = timeToMinutes(workEnd);
  const workingLeft = end !== null && nowMinutes < end;
  const free = workingLeft && data.free_minutes >= 15 ? `${formatDuration(data.free_minutes)} of open time left in your working day.` : null;

  return (
    <section aria-label="Today at a glance" className="bg-background rounded-xl border px-5 py-4">
      <p className="text-muted-foreground mb-1 text-xs font-medium">Today at a glance</p>
      <AiBriefing />
      <p className="text-[15px] leading-relaxed">
        {parts[0]}, {parts.slice(1).join(", ")}.{" "}
        {free && <span className="text-muted-foreground">{free}</span>}
        {upcoming[0] && (
          <span className="text-muted-foreground">
            {" "}
            Next up: <span className="text-foreground">{upcoming[0].title}</span>.
          </span>
        )}
      </p>
    </section>
  );
}

function PriorityTasks({ tasks, date, onOpen }: { tasks: Task[]; date: string; onOpen: (t: Task) => void }) {
  const user = useCurrentUser();
  const complete = useCompleteTask();
  const reopen = useReopenTask();
  const sorted = [...tasks].sort(
    (a, b) => Number(b.is_overdue) - Number(a.is_overdue) || PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority],
  );
  if (!sorted.length) return <Empty>Nothing due today. Plan something from your task list.</Empty>;
  const toggle = (t: Task) =>
    complete.mutate(t.id, {
      onSuccess: () => toast.success("Task completed", { action: { label: "Undo", onClick: () => reopen.mutate(t.id) } }),
      onError: (e) => toast.error(errorMessage(e)),
    });
  return (
    <div className="grid">
      {sorted.slice(0, 7).map((t) => (
        <TaskRow key={t.id} task={t} today={date} timeFormat={user.preferences.time_format} onToggle={toggle} onOpen={onOpen} pending={complete.isPending && complete.variables === t.id} />
      ))}
      {sorted.length > 7 && (
        <Link href="/tasks" className="text-muted-foreground hover:text-foreground px-2 pt-1 text-xs">
          {sorted.length - 7} more for today
        </Link>
      )}
    </div>
  );
}

function HabitsPanel({ data }: { data?: TodayOverview }) {
  const toggle = useToggleHabitDay();
  if (data && data.habits.length === 0) return null;
  return (
    <Panel title="Habits" href="/goals">
      {!data ? (
        <Lines n={2} />
      ) : (
        <ul className="grid gap-1">
          {data.habits.map((h) => (
            <li key={h.id}>
              <button
                type="button"
                role="checkbox"
                aria-checked={h.done_today}
                onClick={() =>
                  toggle.mutate({ id: h.id, day: data.date, done: !h.done_today }, { onError: (e) => toast.error(errorMessage(e)) })
                }
                className="hover:bg-muted/60 flex w-full items-center gap-2.5 rounded-lg px-1 py-1.5 text-left text-sm"
              >
                <span
                  className={cn(
                    "flex size-[18px] shrink-0 items-center justify-center rounded-full border-[1.5px]",
                    h.done_today ? "bg-foreground/80 border-transparent" : "border-muted-foreground/40",
                  )}
                >
                  {h.done_today && <Check className="text-background size-3" strokeWidth={3} />}
                </span>
                <span className={cn("flex-1 truncate", h.done_today && "text-muted-foreground")}>{h.title}</span>
                {h.frequency === "weekly" && (
                  <span className="text-muted-foreground text-xs tabular-nums">
                    {h.period_count}/{h.target_per_period}
                  </span>
                )}
                {h.streak > 0 && (
                  <span className="text-muted-foreground flex items-center gap-0.5 text-xs tabular-nums">
                    <Flame className="size-3 text-amber-500" />
                    {h.streak}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function QuickActions({
  journaled,
  onTask,
  onEvent,
  onReminder,
}: {
  journaled: boolean;
  onTask: () => void;
  onEvent: () => void;
  onReminder: () => void;
}) {
  const { open } = useCommandMenu();
  const comingNext = PRIMARY_NAV.filter((n) => !n.available);
  const cls =
    "bg-background hover:bg-muted/40 flex items-center gap-3 rounded-xl border px-4 py-3 text-left text-sm transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50";
  return (
    <section className="mt-8">
      <h2 className="mb-3 text-sm font-medium">Quick actions</h2>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        <button type="button" onClick={onTask} className={cls}>
          <ListPlus className="text-muted-foreground size-4" /> New task
        </button>
        <button type="button" onClick={onEvent} className={cls}>
          <CalendarPlus className="text-muted-foreground size-4" /> New event
        </button>
        <button type="button" onClick={onReminder} className={cls}>
          <BellRing className="text-muted-foreground size-4" /> Set reminder
        </button>
        <Link href="/journal?mode=new" className={cls}>
          <NotebookPen className="text-muted-foreground size-4" /> {journaled ? "Add to journal" : "Write today's entry"}
        </Link>
        <button type="button" onClick={open} className={cls}>
          <CommandIcon className="text-muted-foreground size-4" />
          <span className="flex-1">Commands</span>
          <Kbd>Ctrl K</Kbd>
        </button>
      </div>
      {comingNext.length > 0 && (
        <p className="text-muted-foreground mt-6 text-xs">
          Coming next: {comingNext.map((n) => n.label).join(", ")}.
        </p>
      )}
    </section>
  );
}

function Panel({
  title,
  href,
  action,
  children,
}: {
  title: string;
  href: string;
  action?: { label: string; onClick: () => void };
  children: React.ReactNode;
}) {
  return (
    <section className="bg-background rounded-xl border p-4" aria-label={title}>
      <div className="mb-2 flex items-center justify-between">
        <Link href={href} className="group flex items-center gap-1 text-sm font-medium">
          {title}
          <ArrowRight className="text-muted-foreground size-3.5 opacity-0 transition-opacity group-hover:opacity-100" />
        </Link>
        {action && (
          <button type="button" onClick={action.onClick} className="text-muted-foreground hover:text-foreground text-xs">
            {action.label}
          </button>
        )}
      </div>
      {children}
    </section>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="text-muted-foreground px-1 py-3 text-sm">{children}</p>;
}

function Lines({ n }: { n: number }) {
  return (
    <div className="grid gap-2.5 py-1">
      {Array.from({ length: n }, (_, i) => (
        <Skeleton key={i} className="h-4" style={{ width: `${80 - i * 12}%` }} />
      ))}
    </div>
  );
}


/** Model-written briefing, shown above the at-a-glance numbers when a model is configured. */
function AiBriefing() {
  const user = useCurrentUser();
  const status = useAssistantStatus();
  const enabled = !!status.data?.configured && user.preferences.daily_briefing;
  const briefing = useBriefing(enabled);
  const refresh = useRefreshBriefing();
  if (!enabled) return null;
  if (briefing.isPending) return <Skeleton className="mb-3 h-10" />;
  if (briefing.isError) {
    return <p className="text-muted-foreground mb-2 text-xs">Couldn&apos;t write today&apos;s briefing: {errorMessage(briefing.error)}</p>;
  }
  return (
    <div className="mb-3 flex items-start gap-2.5 border-b pb-3">
      <Sparkles className="mt-1 size-3.5 shrink-0 text-amber-500" />
      <p className="flex-1 text-[15px] leading-relaxed whitespace-pre-line">{briefing.data.text}</p>
      <button
        type="button"
        aria-label="Rewrite briefing"
        title="Rewrite briefing"
        disabled={refresh.isPending}
        onClick={() => refresh.mutate(undefined, { onError: (e) => toast.error(errorMessage(e)) })}
        className="text-muted-foreground hover:text-foreground mt-1 rounded p-0.5 disabled:opacity-50"
      >
        <RefreshCw className={cn("size-3.5", refresh.isPending && "animate-spin")} />
      </button>
    </div>
  );
}

/** Hands a request to the assistant page, which starts a new conversation with it. */
function AskBar() {
  const router = useRouter();
  const [text, setText] = useState("");
  return (
    <form
      className="bg-background focus-within:ring-ring/40 mt-4 flex items-center gap-2 rounded-xl border py-1.5 pr-1.5 pl-4 shadow-xs focus-within:ring-2"
      onSubmit={(e) => {
        e.preventDefault();
        const t = text.trim();
        if (t) router.push(`/assistant?prompt=${encodeURIComponent(t)}`);
      }}
    >
      <Sparkles className="text-muted-foreground size-4 shrink-0" />
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Ask your assistant: “plan my day”, “remind me to call Mom tomorrow evening”…"
        aria-label="Ask your assistant"
        maxLength={8000}
        className="placeholder:text-muted-foreground min-w-0 flex-1 bg-transparent py-1.5 text-sm outline-none"
      />
      <button
        type="submit"
        aria-label="Ask"
        disabled={!text.trim()}
        className="bg-foreground text-background flex size-8 items-center justify-center rounded-lg disabled:opacity-30"
      >
        <ArrowUp className="size-4" />
      </button>
    </form>
  );
}

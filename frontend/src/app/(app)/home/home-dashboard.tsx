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
import { Fragment, useState, useSyncExternalStore } from "react";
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
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-4xl sm:text-[2.75rem]">
            {greetingFor(local.hour)}, {firstName}
          </h1>
          <p className="text-muted-foreground mt-2 text-sm">{formatLongDate(tz, now)}</p>
        </div>
        <p className="font-display text-muted-foreground text-3xl tabular-nums">{formatClock(tz, fmt, now)}</p>
      </header>

      <AskBar />

      {today.isError ? (
        <ErrorState message={errorMessage(today.error)} onRetry={() => today.refetch()} />
      ) : (
        <>
          <Briefing data={today.data} workEnd={user.profile.work_end} nowMinutes={local.hour * 60 + local.minute} />

          <div className="stagger mt-10 grid grid-cols-1 gap-x-14 gap-y-10 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <div className="grid min-w-0 content-start gap-10">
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
                  <Timeline
                    events={today.data.events}
                    now={now}
                    clock={formatClock(tz, fmt, now)}
                    format={(iso) => formatInstant(iso, tz, fmt)}
                    onOpen={(e) => setEventDialog({ mode: "edit", eventId: e.event_id, occurrenceStart: e.is_recurring ? e.start : undefined })}
                  />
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

            <div className="grid min-w-0 content-start gap-10">
              <Panel title="Reminders" href="/reminders" action={{ label: "Set reminder", onClick: () => setReminderDialog({ mode: "create" }) }}>
                {!today.data ? (
                  <Lines n={2} />
                ) : (
                  <>
                    {today.data.reminders_needing_attention > 0 && (
                      <Link
                        href="/reminders?view=attention"
                        className="bg-warning/12 hover:bg-warning/18 mb-2 flex items-center justify-between rounded-lg px-3 py-2 text-sm transition-colors"
                      >
                        {today.data.reminders_needing_attention} waiting for you to mark done
                        <ArrowRight className="size-3.5" />
                      </Link>
                    )}
                    {today.data.reminders.length === 0 ? (
                      <Empty>No reminders in the next 24 hours.</Empty>
                    ) : (
                      <ul className="grid">
                        {today.data.reminders.map((r) => (
                          <li key={r.id} className="rule-b flex items-center gap-2.5 py-2.5 text-sm last:border-b-0">
                            <BellRing className="text-muted-foreground size-3.5 shrink-0" />
                            <span className="min-w-0 flex-1 truncate">{r.title}</span>
                            <span className="text-muted-foreground shrink-0 text-xs tabular-nums">{r.next_fire_at && relativeInstant(r.next_fire_at, tz, fmt, now)}</span>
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
                  <ul className="grid gap-4">
                    {today.data.goals.map((g) => (
                      <li key={g.id} className="grid gap-2">
                        <div className="flex items-baseline justify-between gap-2 text-sm">
                          <span className="truncate">{g.title}</span>
                          <span className="text-muted-foreground text-xs tabular-nums">{g.progress}%</span>
                        </div>
                        <Progress value={g.progress} aria-label={`${g.title}: ${g.progress}%`} className="h-1" />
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
    <section aria-label="Today at a glance" className="mt-8">
      <AiBriefing />
      <p className="font-display text-xl leading-snug sm:text-[1.4rem]">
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

/**
 * Today's events on one rail, with a line marking the current time between what has passed
 * and what is still to come. All-day events sit above the rail.
 */
function Timeline({
  events,
  now,
  clock,
  format,
  onOpen,
}: {
  events: TodayOverview["events"];
  now: Date;
  clock: string;
  format: (iso: string) => string;
  onOpen: (e: TodayOverview["events"][number]) => void;
}) {
  const allDay = events.filter((e) => e.all_day);
  const timed = events.filter((e) => !e.all_day);
  // The now line goes before the first event that hasn't ended, unless that event is under way.
  const nextIdx = timed.findIndex((e) => new Date(e.end) > now);
  const nowAt = nextIdx === -1 ? timed.length : new Date(timed[nextIdx].start) <= now ? -1 : nextIdx;
  const row = (e: TodayOverview["events"][number]) => {
    const past = new Date(e.end) < now;
    const live = !e.all_day && new Date(e.start) <= now && !past;
    return (
      <li key={`${e.event_id}-${e.start}`} className="grid grid-cols-[4.75rem_minmax(0,1fr)] items-stretch">
        <span className="text-muted-foreground pt-2.5 pr-3 text-right text-xs tabular-nums">
          {e.all_day ? "All day" : format(e.start)}
        </span>
        <button
          type="button"
          onClick={() => onOpen(e)}
          className={cn(
            "hover:bg-muted/50 border-hairline relative flex min-w-0 items-start gap-3 rounded-r-lg border-l py-2 pr-2 pl-4 text-left transition-colors",
          )}
        >
          <span className={cn("absolute top-2.5 -left-[2px] h-[calc(100%-1.25rem)] w-[3px] rounded-full", EVENT_SWATCH[e.color] ?? EVENT_SWATCH.default, past && "opacity-35")} />
          <span className="min-w-0 flex-1">
            <span className={cn("flex items-center gap-1.5 truncate text-sm", past ? "text-muted-foreground" : "font-medium")}>
              {e.title}
              {e.is_recurring && <Repeat className="text-muted-foreground size-3 shrink-0" />}
            </span>
            <span className="text-muted-foreground block truncate text-xs">
              {e.all_day ? e.location : `until ${format(e.end)}${e.location ? `, ${e.location}` : ""}`}
            </span>
          </span>
          {live && <span className="text-brand shrink-0 pt-0.5 text-xs font-medium">Now</span>}
        </button>
      </li>
    );
  };
  const nowLine = (
    <li key="now" aria-label={`Now, ${clock}`} className="grid grid-cols-[4.75rem_minmax(0,1fr)] items-center py-1">
      <span className="text-brand pr-3 text-right text-xs font-medium tabular-nums">{clock}</span>
      <span className="bg-brand h-px" />
    </li>
  );
  return (
    <ul className="grid">
      {allDay.map(row)}
      {timed.map((e, i) => (
        <Fragment key={`${e.event_id}-${e.start}`}>
          {i === nowAt && nowLine}
          {row(e)}
        </Fragment>
      ))}
      {nowAt === timed.length && timed.length > 0 && nowLine}
    </ul>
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
                    h.done_today ? "bg-brand border-transparent" : "border-muted-foreground/40",
                  )}
                >
                  {h.done_today && <Check className="text-brand-foreground size-3" strokeWidth={3} />}
                </span>
                <span className={cn("flex-1 truncate", h.done_today && "text-muted-foreground")}>{h.title}</span>
                {h.frequency === "weekly" && (
                  <span className="text-muted-foreground text-xs tabular-nums">
                    {h.period_count}/{h.target_per_period}
                  </span>
                )}
                {h.streak > 0 && (
                  <span className="text-muted-foreground flex items-center gap-0.5 text-xs tabular-nums">
                    <Flame className="text-warning size-3" />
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
    "ring-hairline hover:bg-background flex items-center gap-3 rounded-xl px-4 py-3 text-left text-sm ring-1 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring";
  return (
    <section className="rule-t mt-12 pt-5">
      <h2 className="mb-4 text-sm font-medium">Quick actions</h2>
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
    <section className="rule-t min-w-0 pt-4" aria-label={title}>
      <div className="mb-3 flex items-center justify-between">
        <Link href={href} className="group font-display flex items-center gap-1.5 text-xl">
          {title}
          <ArrowRight className="text-muted-foreground size-3.5 opacity-0 transition-opacity group-hover:opacity-100" />
        </Link>
        {action && (
          <button type="button" onClick={action.onClick} className="text-muted-foreground hover:text-foreground rounded text-sm transition-colors">
            {action.label}
          </button>
        )}
      </div>
      {children}
    </section>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="text-muted-foreground py-2 text-sm">{children}</p>;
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
    <div className="rule-b mb-5 flex items-start gap-3 pb-5">
      <Sparkles className="text-brand mt-1.5 size-4 shrink-0" />
      <p className="font-display min-w-0 flex-1 text-[1.0625rem] leading-relaxed text-pretty whitespace-pre-line sm:text-lg">
        {briefing.data.text}
      </p>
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

const WIDE = "(min-width: 1024px)";
const subscribeWide = (onChange: () => void) => {
  const mq = matchMedia(WIDE);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
};
/** True when the screen is wide enough for the long example prompt. */
function useWide() {
  return useSyncExternalStore(subscribeWide, () => matchMedia(WIDE).matches, () => true);
}

/** Hands a request to the assistant page, which starts a new conversation with it. */
function AskBar() {
  const router = useRouter();
  const [text, setText] = useState("");
  const wide = useWide();
  return (
    <form
      className="bg-card ring-hairline focus-within:ring-ring flex items-center gap-3 rounded-2xl py-2 pr-2 pl-5 ring-1 transition-shadow focus-within:ring-2"
      onSubmit={(e) => {
        e.preventDefault();
        const t = text.trim();
        if (t) router.push(`/assistant?prompt=${encodeURIComponent(t)}`);
      }}
    >
      <Sparkles className="text-brand size-4 shrink-0" />
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={wide ? "Ask your assistant: “plan my day”, “remind me to call Mom tomorrow evening”…" : "Ask your assistant anything"}
        aria-label="Ask your assistant"
        maxLength={8000}
        className="placeholder:text-muted-foreground min-w-0 flex-1 truncate bg-transparent py-2 text-[15px] outline-none"
      />
      <button
        type="submit"
        aria-label="Ask"
        disabled={!text.trim()}
        className="bg-primary text-primary-foreground flex size-9 items-center justify-center rounded-full transition-opacity disabled:opacity-30"
      >
        <ArrowUp className="size-4" />
      </button>
    </form>
  );
}

"use client";

import {
  CalendarClock,
  Check,
  ChevronRight,
  CircleAlert,
  CircleDashed,
  Clock,
  Loader2,
  Mail,
  Play,
  ShieldCheck,
  Square,
  SquareX,
  Sunrise,
  Target,
  Workflow,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { EmptyState, ErrorState } from "@/components/common/empty-state";
import { Page, PageHeader } from "@/components/common/page";
import { ResizeHandle, usePanelWidth } from "@/components/common/resize-handle";
import { useCurrentUser } from "@/components/shell/user-context";
import { WorkerNotice } from "./worker-notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { ApprovalCard } from "@/features/assistant/approval-card";
import { useNow } from "@/hooks/use-now";
import { relativeInstant } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { AutomationKind, AutomationRunBrief, AutomationRunStep, AutomationWorkflow } from "@/types";
import { useGoals } from "@/features/goals/api";
import {
  isActive,
  useAnswerRun,
  useCancelRun,
  useRun,
  useRunWorkflow,
  useRuns,
  useUpdateWorkflow,
  useWorkflows,
} from "./api";

const ICONS: Record<AutomationKind, LucideIcon> = {
  weekly_review: CalendarClock,
  daily_planning: Sunrise,
  email_followup: Mail,
  goal_planning: Target,
};

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const RUN_STATUS: Record<string, { label: string; tone: string }> = {
  queued: { label: "Starting", tone: "bg-muted-foreground/50" },
  running: { label: "Running", tone: "bg-brand" },
  waiting: { label: "Waiting for you", tone: "bg-warning" },
  succeeded: { label: "Done", tone: "bg-success" },
  failed: { label: "Failed", tone: "bg-destructive" },
  cancelled: { label: "Cancelled", tone: "bg-muted-foreground/40" },
};

export function AutomationsView() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const openRun = params.get("run");
  const workflows = useWorkflows();
  const runs = useRuns();

  const setRun = (id: string | null) => {
    const next = new URLSearchParams(params);
    if (id) next.set("run", id);
    else next.delete("run");
    router.replace(`${pathname}${next.size ? `?${next}` : ""}`, { scroll: false });
  };

  return (
    <Page>
      <PageHeader
        title="Automations"
        description="Workflows that do the routine work for you. Anything that changes your calendar or sends email waits for your approval."
      />

      <WorkerNotice affects="Runs you start wait in the queue, and scheduled ones don't start." />

      <section aria-label="Workflows" className="grid gap-3">
        {workflows.isPending ? (
          [0, 1, 2].map((i) => <Skeleton key={i} className="h-40 rounded-xl" />)
        ) : workflows.isError ? (
          <ErrorState message={errorMessage(workflows.error)} onRetry={() => workflows.refetch()} />
        ) : (
          workflows.data.map((w) => <WorkflowCard key={w.kind} wf={w} onOpenRun={setRun} />)
        )}
      </section>

      <section aria-labelledby="history" className="mt-12">
        <h2 id="history" className="mb-3 text-sm font-medium">
          History
        </h2>
        {runs.isPending ? (
          <Skeleton className="h-24 rounded-xl" />
        ) : runs.isError ? (
          <ErrorState message={errorMessage(runs.error)} onRetry={() => runs.refetch()} />
        ) : runs.data.length === 0 ? (
          <div className="rounded-xl">
            <EmptyState
              icon={Workflow}
              title="No runs yet"
              description="Run a workflow above, or turn on its schedule. Each run's steps and results show up here."
            />
          </div>
        ) : (
          <ul className="stagger bg-card ring-hairline divide-hairline divide-y overflow-hidden rounded-xl ring-1">
            {runs.data.map((r) => (
              <RunRow key={r.id} run={r} onOpen={() => setRun(r.id)} />
            ))}
          </ul>
        )}
      </section>

      <RunSheet runId={openRun} onClose={() => setRun(null)} />
    </Page>
  );
}

// ── workflow card ─────────────────────────────────────────────────────────────────────

function WorkflowCard({ wf, onOpenRun }: { wf: AutomationWorkflow; onOpenRun: (id: string) => void }) {
  const user = useCurrentUser();
  const now = useNow();
  const update = useUpdateWorkflow();
  const runNow = useRunWorkflow();
  const Icon = ICONS[wf.kind];
  const last = wf.last_run;
  // Goal planning runs per goal, so one in progress doesn't block planning another goal.
  const busy = !wf.input_key && !!last && (isActive(last.status) || last.status === "waiting");
  const tz = user.profile.timezone;
  const fmt = user.preferences.time_format;

  async function start() {
    try {
      const run = await runNow.mutateAsync({ kind: wf.kind });
      onOpenRun(run.id);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  async function toggle(enabled: boolean) {
    try {
      const res = await update.mutateAsync({ kind: wf.kind, enabled });
      if (enabled && res.next_run_at) toast.success(`Next run ${relativeInstant(res.next_run_at, tz, fmt, now)}`);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <article className="bg-card ring-hairline grid gap-4 rounded-xl p-5 ring-1">
      <div className="flex flex-wrap items-start gap-4">
        <div className="text-brand ring-hairline flex size-9 shrink-0 items-center justify-center rounded-full ring-1">
          <Icon className="size-4" />
        </div>
        <div className="order-last grid w-full min-w-0 gap-1 sm:order-none sm:w-auto sm:flex-1">
          <h3 className="font-medium">{wf.name}</h3>
          <p className="text-muted-foreground text-sm">{wf.description}</p>
        </div>
        <div className="ml-auto sm:ml-0">
        {wf.input_key === "goal_id" ? (
          <GoalPicker wf={wf} onStarted={onOpenRun} />
        ) : (
          <Button
            size="sm"
            variant={busy ? "outline" : "default"}
            onClick={busy && last ? () => onOpenRun(last.id) : start}
            disabled={runNow.isPending || (!busy && !!wf.blocked_reason)}
          >
            {busy ? (
              <>
                View run <ChevronRight />
              </>
            ) : runNow.isPending ? (
              <>
                <Loader2 className="animate-spin" /> Starting
              </>
            ) : (
              <>
                <Play /> Run now
              </>
            )}
          </Button>
        )}
        </div>
      </div>

      <ol className="text-muted-foreground flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs sm:pl-13">
        {wf.steps.map((s, i) => (
          <li key={s} className="flex items-center gap-1.5">
            {i > 0 && <ChevronRight className="size-3 opacity-50" />}
            <span>{s}</span>
          </li>
        ))}
      </ol>

      {wf.blocked_reason && (
        <p className="flex items-start gap-1.5 text-xs text-warning-ink sm:ml-13">
          <CircleAlert className="mt-px size-3.5 shrink-0" />
          <span>
            {wf.blocked_reason}{" "}
            <Link
              href={
                wf.blocked_reason.includes("AI model")
                  ? "/settings?tab=ai"
                  : wf.blocked_reason.includes("Permissions")
                    ? "/settings?tab=permissions"
                    : "/settings?tab=connections"
              }
              className="text-foreground underline underline-offset-4"
            >
              Open settings
            </Link>
          </span>
        </p>
      )}

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t pt-4 text-sm sm:ml-13">
        {wf.schedulable ? (
          <>
            <label className="flex items-center gap-2">
              <Switch
                checked={wf.enabled}
                onCheckedChange={toggle}
                disabled={update.isPending}
                aria-label={`Run ${wf.name} on a schedule`}
              />
              <span>{wf.enabled ? "Scheduled" : "Off"}</span>
            </label>
            <ScheduleEditor wf={wf} />
            {wf.enabled && wf.next_run_at && (
              <span className="text-muted-foreground text-xs">Next: {relativeInstant(wf.next_run_at, tz, fmt, now)}</span>
            )}
          </>
        ) : (
          <span className="text-muted-foreground text-xs">Runs when you start it</span>
        )}
        {last && (
          <button
            type="button"
            onClick={() => onOpenRun(last.id)}
            className="text-muted-foreground hover:text-foreground ml-auto flex min-w-0 items-center gap-2 text-xs"
          >
            <StatusDot status={last.status} />
            <span className="truncate">
              {last.status === "succeeded" ? (last.summary ?? "Done") : RUN_STATUS[last.status]?.label}
              {", "}
              {relativeInstant(last.created_at, tz, fmt, now)}
            </span>
          </button>
        )}
      </div>
    </article>
  );
}

function GoalPicker({ wf, onStarted }: { wf: AutomationWorkflow; onStarted: (runId: string) => void }) {
  const [open, setOpen] = useState(false);
  const goals = useGoals("active");
  const runNow = useRunWorkflow();

  async function plan(goalId: string) {
    try {
      const run = await runNow.mutateAsync({ kind: wf.kind, goalId });
      setOpen(false);
      onStarted(run.id);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button size="sm" disabled={!!wf.blocked_reason}>
          <Play /> Plan a goal
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="grid w-72 gap-1 p-1.5">
        <p className="text-muted-foreground px-2 pt-1 pb-1.5 text-xs">Which goal?</p>
        {goals.isPending ? (
          <Skeleton className="m-1 h-8" />
        ) : goals.isError ? (
          <p className="text-destructive px-2 py-1.5 text-xs">{errorMessage(goals.error)}</p>
        ) : goals.data.length === 0 ? (
          <p className="text-muted-foreground px-2 py-1.5 text-sm">
            No active goals yet.{" "}
            <Link href="/goals" className="text-foreground underline underline-offset-4">
              Create one
            </Link>
          </p>
        ) : (
          <ul className="grid max-h-72 gap-0.5 overflow-y-auto">
            {goals.data.map((g) => (
              <li key={g.id}>
                <button
                  type="button"
                  disabled={runNow.isPending}
                  onClick={() => plan(g.id)}
                  className="hover:bg-muted flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-sm disabled:opacity-50"
                >
                  <span className="truncate">{g.title}</span>
                  <span className="text-muted-foreground shrink-0 text-xs tabular-nums">{g.progress}%</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </PopoverContent>
    </Popover>
  );
}

function ScheduleEditor({ wf }: { wf: AutomationWorkflow }) {
  const update = useUpdateWorkflow();
  const [open, setOpen] = useState(false);
  const [days, setDays] = useState<number[]>(wf.schedule.weekdays);
  const [time, setTime] = useState(wf.schedule.time);

  async function save() {
    try {
      await update.mutateAsync({ kind: wf.kind, schedule: { weekdays: days, time } });
      setOpen(false);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <Popover
      open={open}
      onOpenChange={(o) => {
        setOpen(o);
        if (o) {
          setDays(wf.schedule.weekdays);
          setTime(wf.schedule.time);
        }
      }}
    >
      <PopoverTrigger asChild>
        <button
          type="button"
          className="text-muted-foreground hover:text-foreground flex items-center gap-1.5 text-xs underline-offset-4 hover:underline"
        >
          <Clock className="size-3.5" /> {wf.schedule_text}
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="grid w-72 gap-4">
        <div className="grid gap-2">
          <span className="text-xs font-medium">Days</span>
          <div className="flex gap-1" role="group" aria-label="Days">
            {WEEKDAYS.map((d, i) => {
              const on = days.includes(i);
              return (
                <button
                  key={d}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setDays(on ? days.filter((x) => x !== i) : [...days, i].sort())}
                  className={cn(
                    "h-8 flex-1 rounded-md border text-xs transition-colors",
                    on ? "bg-primary text-primary-foreground border-primary" : "hover:bg-muted",
                  )}
                >
                  {d.slice(0, 2)}
                </button>
              );
            })}
          </div>
        </div>
        <label className="grid gap-2">
          <span className="text-xs font-medium">Time (your timezone)</span>
          <Input type="time" value={time} onChange={(e) => setTime(e.target.value)} required />
        </label>
        <Button size="sm" onClick={save} disabled={update.isPending || days.length === 0 || !time}>
          Save schedule
        </Button>
      </PopoverContent>
    </Popover>
  );
}

// ── history ───────────────────────────────────────────────────────────────────────────

function StatusDot({ status }: { status: string }) {
  const s = RUN_STATUS[status];
  return (
    <span
      aria-hidden
      className={cn("size-2 shrink-0 rounded-full", s?.tone, isActive(status) && "animate-pulse")}
    />
  );
}

function RunRow({ run, onOpen }: { run: AutomationRunBrief; onOpen: () => void }) {
  const user = useCurrentUser();
  const now = useNow();
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="hover:bg-muted/50 flex w-full items-center gap-3 px-4 py-3 text-left text-sm transition-colors"
      >
        <StatusDot status={run.status} />
        <span className="grid min-w-0 flex-1 gap-0.5">
          <span className="flex items-center gap-2">
            <span className="font-medium">{run.title}</span>
            <span className="text-muted-foreground text-xs">
              {RUN_STATUS[run.status]?.label}
              {run.trigger === "schedule" && ", scheduled"}
            </span>
          </span>
          {(run.summary || run.error) && (
            <span className={cn("truncate text-xs", run.error ? "text-destructive" : "text-muted-foreground")}>
              {run.error ?? run.summary}
            </span>
          )}
        </span>
        <span className="text-muted-foreground shrink-0 text-xs tabular-nums">
          {relativeInstant(run.created_at, user.profile.timezone, user.preferences.time_format, now)}
        </span>
        <ChevronRight className="text-muted-foreground size-4 shrink-0" />
      </button>
    </li>
  );
}

// ── run detail ────────────────────────────────────────────────────────────────────────

const STEP_ICON: Record<AutomationRunStep["status"], { icon: LucideIcon; tone: string; spin?: boolean }> = {
  pending: { icon: CircleDashed, tone: "text-muted-foreground/60" },
  running: { icon: Loader2, tone: "text-brand", spin: true },
  waiting: { icon: ShieldCheck, tone: "text-warning-ink" },
  succeeded: { icon: Check, tone: "text-success" },
  failed: { icon: CircleAlert, tone: "text-destructive" },
  skipped: { icon: SquareX, tone: "text-muted-foreground/50" },
};

function RunSheet({ runId, onClose }: { runId: string | null; onClose: () => void }) {
  const run = useRun(runId);
  const cancel = useCancelRun();
  const panel = usePanelWidth("autolife:run-panel-width", 576);
  const data = run.data;
  const stoppable = !!data && (isActive(data.status) || data.status === "waiting");

  async function stop() {
    if (!data) return;
    try {
      await cancel.mutateAsync(data.id);
      toast.success("Run cancelled. Nothing pending was carried out.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <Sheet open={!!runId} onOpenChange={(o) => !o && onClose()}>
      <SheetContent
        style={{ "--panel-w": `${panel.width}px` } as React.CSSProperties}
        className="gap-0 overflow-visible data-[side=right]:w-full data-[side=right]:sm:w-(--panel-w) data-[side=right]:sm:max-w-none"
      >
        <ResizeHandle width={panel.width} onResize={panel.setWidth} onReset={panel.reset} label="Resize run panel" />
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
          <SheetHeader className="border-b">
            <SheetTitle className="flex items-center gap-2">
              {data && <StatusDot status={data.status} />}
              {data?.title ?? "Run"}
            </SheetTitle>
            <SheetDescription>
              {data
                ? `${RUN_STATUS[data.status]?.label}${data.trigger === "schedule" ? ", started by its schedule" : ""}`
                : "Loading…"}
            </SheetDescription>
          </SheetHeader>

          {run.isPending ? (
            <div className="grid gap-3 p-4">
              <Skeleton className="h-6" />
              <Skeleton className="h-6" />
              <Skeleton className="h-6" />
            </div>
          ) : run.isError ? (
            <div className="p-4">
              <ErrorState message={errorMessage(run.error)} onRetry={() => run.refetch()} />
            </div>
          ) : data ? (
            <div className="grid gap-6 p-4">
              <ol className="grid gap-3" aria-label="Steps">
                {data.steps.map((s) => {
                  const st = STEP_ICON[s.status];
                  return (
                    <li key={s.position} className="flex gap-3">
                      <st.icon className={cn("mt-0.5 size-4 shrink-0", st.tone, st.spin && "animate-spin")} />
                      <div className="grid min-w-0 gap-0.5">
                        <span className={cn("text-sm", s.status === "skipped" && "text-muted-foreground")}>{s.title}</span>
                        {s.status === "failed" && s.error ? (
                          <span className="text-destructive text-xs">{s.error}</span>
                        ) : (
                          s.detail && <span className="text-muted-foreground text-xs">{s.detail}</span>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ol>

              {data.status === "waiting" && data.waiting_for === "input" && data.questions.length > 0 && (
                <QuestionsForm key={data.id + data.questions.join("|")} runId={data.id} questions={data.questions} />
              )}

              {data.error && (
                <p className="bg-destructive/8 text-destructive rounded-lg px-3 py-2 text-sm">
                  {data.error}
                </p>
              )}

              {data.approvals.length > 0 && (
                <section className="grid gap-3" aria-label="Proposed actions">
                  <h3 className="text-sm font-medium">
                    {data.status === "waiting" ? "Waiting for your approval" : "Proposed actions"}
                  </h3>
                  {data.approvals.map((a) => (
                    <ApprovalCard key={a.id} approval={a} />
                  ))}
                </section>
              )}

              {data.report && (
                <section className="markdown bg-muted/40 rounded-xl px-4 py-3 text-sm" aria-label="Report">
                  <Markdown remarkPlugins={[remarkGfm]}>{data.report}</Markdown>
                </section>
              )}

              {stoppable && (
                <div>
                  <Button variant="outline" size="sm" onClick={stop} disabled={cancel.isPending}>
                    <Square /> Cancel run
                  </Button>
                </div>
              )}
            </div>
          ) : null}
        </div>
      </SheetContent>
    </Sheet>
  );
}

function QuestionsForm({ runId, questions }: { runId: string; questions: string[] }) {
  const [answers, setAnswers] = useState<string[]>(() => questions.map(() => ""));
  const answer = useAnswerRun();

  async function send(skip: boolean) {
    try {
      await answer.mutateAsync({ id: runId, answers: skip ? [] : answers, skip });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        send(false);
      }}
      className="ring-warning/45 before:bg-warning relative grid gap-4 overflow-hidden rounded-xl p-4 pl-5 ring-1 before:absolute before:inset-y-0 before:left-0 before:w-[3px]"
    >
      <div className="grid gap-0.5">
        <h3 className="text-sm font-medium">A few questions first</h3>
        <p className="text-muted-foreground text-xs">
          So the plan fits you. Leave any blank, or skip them and the plan will state its assumptions.
        </p>
      </div>
      {questions.map((q, i) => (
        <label key={q} className="grid gap-1.5">
          <span className="text-sm">{q}</span>
          <Textarea
            rows={2}
            maxLength={1000}
            value={answers[i]}
            onChange={(e) => setAnswers(answers.map((a, j) => (j === i ? e.target.value : a)))}
          />
        </label>
      ))}
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={answer.isPending || answers.every((a) => !a.trim())}>
          Continue
        </Button>
        <Button type="button" size="sm" variant="ghost" disabled={answer.isPending} onClick={() => send(true)}>
          Skip questions
        </Button>
      </div>
    </form>
  );
}

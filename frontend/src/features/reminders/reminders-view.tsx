"use client";

import { useQuery } from "@tanstack/react-query";
import { BellOff, BellRing, CalendarDays, Check, CheckSquare, Pencil, Plus, Repeat, Undo2 } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { EmptyState, ErrorState } from "@/components/common/empty-state";
import { Page, PageHeader } from "@/components/common/page";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useNow } from "@/hooks/use-now";
import { api } from "@/lib/api";
import { relativeInstant } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { describeRule } from "@/lib/recurrence";
import { cn } from "@/lib/utils";
import type { Reminder } from "@/types";
import { useCompleteReminder, useReminders, useUpdateReminder, type ReminderView } from "./api";
import { ReminderDialog, type ReminderDialogState } from "./reminder-dialog";
import { SnoozeMenu } from "./snooze-menu";
import { WorkerNotice } from "@/features/automations/worker-notice";

const VIEWS: { id: ReminderView; label: string }[] = [
  { id: "upcoming", label: "Upcoming" },
  { id: "attention", label: "Needs attention" },
  { id: "completed", label: "Done" },
];

export function RemindersView() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const view = (VIEWS.find((v) => v.id === params.get("view"))?.id ?? "upcoming") as ReminderView;
  const linkedId = params.get("reminder");
  const [dialog, setDialog] = useState<ReminderDialogState>(null);
  const list = useReminders(view);
  const attention = useReminders("attention");

  const linked = useQuery({
    queryKey: ["reminders", "one", linkedId],
    queryFn: () => api<Reminder>(`/reminders/${linkedId}`),
    enabled: !!linkedId,
  });

  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    router.replace(`${pathname}${next.size ? `?${next}` : ""}`, { scroll: false });
  };

  return (
    <Page>
      <PageHeader
        title="Reminders"
        description="Delivered by the server, even when this tab is closed."
        actions={
          <Button onClick={() => setDialog({ mode: "create" })}>
            <Plus /> New reminder
          </Button>
        }
      />

      <WorkerNotice affects="Reminders aren't delivered while it's down." />

      <nav aria-label="Reminder views" className="border-hairline mb-6 flex gap-1 overflow-x-auto border-b [scrollbar-width:none]">
        {VIEWS.map((v) => {
          const active = v.id === view;
          const count = v.id === "attention" ? attention.data?.length : undefined;
          return (
            <button
              key={v.id}
              type="button"
              aria-current={active ? "page" : undefined}
              onClick={() => setParam("view", v.id === "upcoming" ? null : v.id)}
              className={cn(
                "-mb-px flex items-center gap-1.5 border-b-2 px-3 pb-2.5 text-sm whitespace-nowrap transition-colors",
                active
                  ? "border-brand text-foreground font-medium"
                  : "text-muted-foreground hover:text-foreground border-transparent",
              )}
            >
              {v.label}
              {!!count && (
                <span className="rounded-full bg-warning/15 px-1.5 text-xs text-warning-ink tabular-nums">
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {linkedId && linked.data && (
        <div className="bg-card ring-hairline mb-6 rounded-xl p-1 ring-1">
          <ReminderRow reminder={linked.data} onEdit={(r) => setDialog({ mode: "edit", reminder: r })} />
          <div className="flex justify-end px-2 pb-1">
            <Button variant="ghost" size="xs" onClick={() => setParam("reminder", null)}>
              Dismiss
            </Button>
          </div>
        </div>
      )}

      {list.isPending ? (
        <div className="grid gap-4 py-2">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-10" />
          ))}
        </div>
      ) : list.isError ? (
        <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} />
      ) : list.data.length === 0 ? (
        view === "upcoming" ? (
          <EmptyState
            icon={BellRing}
            title="No reminders set"
            description="Set one for anything you don't want to keep in your head."
            action={
              <Button variant="outline" onClick={() => setDialog({ mode: "create" })}>
                <Plus /> New reminder
              </Button>
            }
          />
        ) : view === "attention" ? (
          <EmptyState icon={Check} title="Nothing waiting on you" description="Reminders that have gone off appear here until you mark them done." />
        ) : (
          <EmptyState icon={BellOff} title="No finished reminders" />
        )
      ) : (
        <div className="stagger grid">
          {list.data.map((r) => (
            <ReminderRow key={r.id} reminder={r} onEdit={(x) => setDialog({ mode: "edit", reminder: x })} />
          ))}
        </div>
      )}

      <ReminderDialog state={dialog} onClose={() => setDialog(null)} />
    </Page>
  );
}

function ReminderRow({ reminder: r, onEdit }: { reminder: Reminder; onEdit: (r: Reminder) => void }) {
  const user = useCurrentUser();
  const now = useNow();
  const complete = useCompleteReminder();
  const update = useUpdateReminder();
  const tz = user.profile.timezone;
  const fmt = user.preferences.time_format;
  const finished = r.status === "completed" || r.status === "cancelled";
  const fired = r.status === "fired";

  let when: string;
  if (finished) when = r.completed_at ? `Done ${relativeInstant(r.completed_at, tz, fmt, now)}` : "Cancelled";
  else if (fired && r.last_fired_at) when = `Went off ${relativeInstant(r.last_fired_at, tz, fmt, now)}`;
  else if (r.next_fire_at) when = relativeInstant(r.next_fire_at, tz, fmt, now);
  else when = "Not scheduled";

  const markDone = () =>
    complete.mutate(r.id, {
      onSuccess: () => toast.success(r.recurrence_rule ? "Series finished" : "Reminder done"),
      onError: (e) => toast.error(errorMessage(e)),
    });

  return (
    <div className="group hover:bg-muted/50 flex items-center gap-3 rounded-lg px-2 py-2.5 transition-colors">
      <span
        className={cn(
          "flex size-8 shrink-0 items-center justify-center rounded-lg border",
          fired && "border-warning/40 bg-warning/10 text-warning-ink",
          finished && "text-muted-foreground",
        )}
      >
        {r.event_id ? <CalendarDays className="size-4" /> : r.task_id ? <CheckSquare className="size-4" /> : <BellRing className="size-4" />}
      </span>
      <div className="min-w-0 flex-1">
        <p className={cn("truncate text-sm", finished && "text-muted-foreground line-through")}>{r.title}</p>
        <p className="text-muted-foreground flex flex-wrap items-center gap-x-2 text-xs">
          <span>{when}</span>
          {r.snoozed_until && !finished && <span>Snoozed</span>}
          {r.recurrence_rule && (
            <span className="inline-flex items-center gap-1">
              <Repeat className="size-3" />
              {describeRule(r.recurrence_rule)}
            </span>
          )}
          {r.notes && <span className="truncate">{r.notes}</span>}
        </p>
      </div>
      <div className="flex items-center gap-0.5">
        {!finished && (
          <>
            <SnoozeMenu reminderId={r.id} />
            <Button variant="ghost" size="icon-sm" aria-label="Edit reminder" onClick={() => onEdit(r)}>
              <Pencil />
            </Button>
            <Button variant="ghost" size="icon-sm" aria-label="Mark done" onClick={markDone} disabled={complete.isPending}>
              <Check />
            </Button>
          </>
        )}
        {finished && !r.event_id && (
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Remind me again"
            title="Remind me again"
            onClick={() => onEdit(r)}
            disabled={update.isPending}
          >
            <Undo2 />
          </Button>
        )}
      </div>
    </div>
  );
}

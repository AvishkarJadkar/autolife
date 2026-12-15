"use client";

import { Check, Flame, MoreHorizontal, Plus, Repeat } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Field, FormError } from "@/components/common/field";
import { useCurrentUser } from "@/components/shell/user-context";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { addDays, formatDay, todayIn } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { Goal, Habit } from "@/types";
import { useCreateHabit, useDeleteHabit, useHabits, useToggleHabitDay, useUpdateHabit } from "./api";

const HABIT_COLORS = ["slate", "blue", "green", "amber", "rose", "violet"] as const;
const FILL: Record<string, string> = {
  slate: "bg-foreground/80",
  blue: "bg-chart-1",
  green: "bg-chart-2",
  amber: "bg-chart-3",
  rose: "bg-chart-4",
  violet: "bg-chart-5",
};

export function HabitsSection({ goals }: { goals: Goal[] }) {
  const habits = useHabits();
  const [dialog, setDialog] = useState<{ habit: Habit | null } | null>(null);

  return (
    <section aria-labelledby="habits-heading">
      <div className="mb-3 flex items-center justify-between">
        <h2 id="habits-heading" className="text-sm font-medium">
          Habits
        </h2>
        <Button variant="ghost" size="sm" onClick={() => setDialog({ habit: null })}>
          <Plus /> Add habit
        </Button>
      </div>
      {habits.isPending ? (
        <Skeleton className="h-28 rounded-xl" />
      ) : habits.isError ? (
        <p className="text-destructive text-sm">{errorMessage(habits.error)}</p>
      ) : habits.data.length === 0 ? (
        <button
          type="button"
          onClick={() => setDialog({ habit: null })}
          className="text-muted-foreground hover:text-foreground hover:bg-muted/40 w-full rounded-xl border border-dashed border-input px-4 py-8 text-center text-sm transition-colors"
        >
          Build a routine: add a daily or weekly habit and check it off here.
        </button>
      ) : (
        <div className="stagger bg-card ring-hairline divide-hairline divide-y rounded-xl ring-1">
          {habits.data.map((h) => (
            <HabitRow key={h.id} habit={h} goal={goals.find((g) => g.id === h.goal_id)} onEdit={() => setDialog({ habit: h })} />
          ))}
        </div>
      )}
      <Dialog open={dialog !== null} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="sm:max-w-md">
          {dialog && <HabitForm key={dialog.habit?.id ?? "new"} habit={dialog.habit} goals={goals} onClose={() => setDialog(null)} />}
        </DialogContent>
      </Dialog>
    </section>
  );
}

function HabitRow({ habit: h, goal, onEdit }: { habit: Habit; goal?: Goal; onEdit: () => void }) {
  const user = useCurrentUser();
  const today = todayIn(user.profile.timezone);
  const toggle = useToggleHabitDay();
  const update = useUpdateHabit();
  const remove = useDeleteHabit();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const done = new Set(h.history);
  const week = Array.from({ length: 7 }, (_, i) => addDays(today, i - 6));

  const set = (day: string, value: boolean) =>
    toggle.mutate({ id: h.id, day, done: value }, { onError: (e) => toast.error(errorMessage(e)) });

  const progress =
    h.frequency === "weekly" ? `${h.period_count}/${h.target_per_period} this week` : h.done_today ? "Done today" : "Not yet today";

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
      <button
        type="button"
        role="checkbox"
        aria-checked={h.done_today}
        aria-label={`${h.title}: ${h.done_today ? "done today" : "mark done today"}`}
        onClick={() => set(today, !h.done_today)}
        className={cn(
          "flex size-8 shrink-0 items-center justify-center rounded-full border-2 transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
          h.done_today ? cn(FILL[h.color] ?? FILL.slate, "border-transparent text-white") : "hover:bg-muted",
        )}
      >
        {h.done_today && <Check className="size-4" strokeWidth={3} />}
      </button>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{h.title}</p>
        <p className="text-muted-foreground flex flex-wrap items-center gap-x-2 text-xs">
          <span>{progress}</span>
          {h.frequency === "weekly" && <Repeat className="size-3" aria-label="Weekly" />}
          {goal && <span className="truncate">for {goal.title}</span>}
        </p>
      </div>
      <div className="flex items-center gap-1" aria-label="Last 7 days">
        {week.map((d) => {
          const on = done.has(d);
          return (
            <button
              key={d}
              type="button"
              aria-pressed={on}
              aria-label={`${formatDay(d, { weekday: "long", day: "numeric", month: "short" })}: ${on ? "done" : "not done"}`}
              title={formatDay(d, { weekday: "short", day: "numeric" })}
              onClick={() => set(d, !on)}
              className={cn(
                "size-4 rounded-[5px] transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring",
                on ? (FILL[h.color] ?? FILL.slate) : "bg-muted hover:bg-muted-foreground/20",
                d === today && !on && "ring-foreground/30 ring-1",
              )}
            />
          );
        })}
      </div>
      <span
        className={cn("flex w-12 items-center justify-end gap-1 text-sm tabular-nums", !h.streak && "text-muted-foreground")}
        title={`Current streak${h.frequency === "weekly" ? " (weeks)" : " (days)"}. Best: ${h.best_streak}`}
      >
        <Flame className={cn("size-3.5", h.streak ? "text-warning" : "")} />
        {h.streak}
      </span>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={`Options for ${h.title}`}>
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={onEdit}>Edit</DropdownMenuItem>
          <DropdownMenuItem
            onSelect={() =>
              update.mutate(
                { id: h.id, body: { archived: true } },
                { onSuccess: () => toast.success("Habit archived"), onError: (e) => toast.error(errorMessage(e)) },
              )
            }
          >
            Archive
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem variant="destructive" onSelect={() => setConfirmDelete(true)}>
            Delete…
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete “{h.title}”?</AlertDialogTitle>
            <AlertDialogDescription>
              This permanently removes the habit and all of its check-ins. Archive it instead to keep the history.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() =>
                remove.mutate(h.id, {
                  onSuccess: () => toast.success("Habit deleted"),
                  onError: (e) => toast.error(errorMessage(e)),
                })
              }
            >
              Delete permanently
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

function HabitForm({ habit, goals, onClose }: { habit: Habit | null; goals: Goal[]; onClose: () => void }) {
  const [title, setTitle] = useState(habit?.title ?? "");
  const [frequency, setFrequency] = useState<"daily" | "weekly">(habit?.frequency ?? "daily");
  const [target, setTarget] = useState(String(habit?.target_per_period ?? 3));
  const [color, setColor] = useState(habit?.color ?? "slate");
  const [goalId, setGoalId] = useState(habit?.goal_id ?? "none");
  const [error, setError] = useState<string | null>(null);
  const create = useCreateHabit();
  const update = useUpdateHabit();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return setError("Name the habit");
    const body = {
      title: title.trim(),
      frequency,
      target_per_period: frequency === "weekly" ? Number(target) : 1,
      color: color as (typeof HABIT_COLORS)[number],
      goal_id: goalId === "none" ? null : goalId,
    };
    try {
      if (habit) await update.mutateAsync({ id: habit.id, body });
      else await create.mutateAsync(body);
      toast.success(habit ? "Habit updated" : "Habit added");
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-5">
      <DialogHeader>
        <DialogTitle>{habit ? "Edit habit" : "New habit"}</DialogTitle>
        <DialogDescription>Small and specific works best, like “Read 10 pages”.</DialogDescription>
      </DialogHeader>
      <FormError message={error} />
      <Field id="habit-title" label="Habit">
        <Input id="habit-title" autoFocus value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field id="habit-freq" label="How often">
          <Select value={frequency} onValueChange={(v) => setFrequency(v as "daily" | "weekly")}>
            <SelectTrigger id="habit-freq" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="daily">Every day</SelectItem>
              <SelectItem value="weekly">Times per week</SelectItem>
            </SelectContent>
          </Select>
        </Field>
        {frequency === "weekly" && (
          <Field id="habit-target" label="Times a week">
            <Select value={target} onValueChange={setTarget}>
              <SelectTrigger id="habit-target" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {[1, 2, 3, 4, 5, 6, 7].map((n) => (
                  <SelectItem key={n} value={String(n)}>
                    {n}×
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
        )}
      </div>
      {goals.length > 0 && (
        <Field id="habit-goal" label="Supports goal">
          <Select value={goalId} onValueChange={setGoalId}>
            <SelectTrigger id="habit-goal" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">None</SelectItem>
              {goals.map((g) => (
                <SelectItem key={g.id} value={g.id}>
                  {g.title}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
      )}
      <fieldset>
        <legend className="mb-2 text-sm font-medium">Colour</legend>
        <div className="flex gap-2">
          {HABIT_COLORS.map((c) => (
            <button
              key={c}
              type="button"
              aria-label={c}
              aria-pressed={color === c}
              onClick={() => setColor(c)}
              className={cn("ring-offset-background size-6 rounded-full ring-offset-2", FILL[c], color === c && "ring-foreground/70 ring-2")}
            />
          ))}
        </div>
      </fieldset>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={create.isPending || update.isPending}>
          {habit ? "Save" : "Add habit"}
        </Button>
      </DialogFooter>
    </form>
  );
}

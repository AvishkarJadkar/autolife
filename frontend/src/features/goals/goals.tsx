"use client";

import { Archive, CheckCircle2, Plus, RotateCcw, Target, Trash2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { DatePicker } from "@/components/common/date-picker";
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
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { PlanGoalButton } from "@/features/automations/plan-goal-button";
import { useCreateTask, useTasks } from "@/features/tasks/api";
import { diffDays, relativeDay, todayIn } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { Goal } from "@/types";
import { useAddMilestone, useCreateGoal, useDeleteGoal, useDeleteMilestone, useUpdateGoal, useUpdateMilestone } from "./api";

function targetLabel(target: string | null, today: string) {
  if (!target) return null;
  const diff = diffDays(target, today);
  if (diff < 0) return { text: `Target passed ${relativeDay(target, today).toLowerCase()}`, late: true };
  if (diff <= 6) return { text: `Due ${relativeDay(target, today).toLowerCase()}`, late: false };
  if (diff < 60) return { text: `${Math.round(diff / 7)} weeks left`, late: false };
  return { text: `${Math.round(diff / 30)} months left`, late: false };
}

export function GoalCard({ goal, onOpen }: { goal: Goal; onOpen: () => void }) {
  const user = useCurrentUser();
  const today = todayIn(user.profile.timezone);
  const t = targetLabel(goal.target_date, today);
  const msDone = goal.milestones.filter((m) => m.completed_at).length;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="bg-card ring-hairline hover:ring-foreground/20 grid gap-3 rounded-xl p-4 text-left ring-1 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate font-medium">{goal.title}</p>
          <p className="text-muted-foreground mt-0.5 text-xs">
            {[goal.category, t?.text].filter(Boolean).join(", ") || "No target date"}
          </p>
        </div>
        {goal.status === "completed" && <CheckCircle2 className="size-4 shrink-0 text-success" />}
      </div>
      <div className="grid gap-1.5">
        <Progress value={goal.progress} aria-label={`${goal.progress}% complete`} />
        <div className="text-muted-foreground flex justify-between text-xs">
          <span>
            {goal.milestones.length > 0 && `${msDone}/${goal.milestones.length} milestones`}
            {goal.milestones.length > 0 && goal.tasks_total > 0 && ", "}
            {goal.tasks_total > 0 && `${goal.tasks_done}/${goal.tasks_total} tasks`}
          </span>
          <span className="tabular-nums">{goal.progress}%</span>
        </div>
      </div>
    </button>
  );
}

export function NewGoalDialogBody({ onClose, onCreated }: { onClose: () => void; onCreated: (g: Goal) => void }) {
  const user = useCurrentUser();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [target, setTarget] = useState<string | null>(null);
  const [milestones, setMilestones] = useState<string[]>(["", ""]);
  const [error, setError] = useState<string | null>(null);
  const create = useCreateGoal();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return setError("What do you want to achieve?");
    try {
      const g = await create.mutateAsync({
        title: title.trim(),
        description: description.trim() || null,
        target_date: target,
        milestones: milestones.map((m) => m.trim()).filter(Boolean).map((t) => ({ title: t })),
      });
      toast.success("Goal created");
      onCreated(g);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <form onSubmit={submit} className="flex h-full flex-col">
      <SheetHeader className="border-b">
        <SheetTitle>New goal</SheetTitle>
        <SheetDescription>Break it into milestones; link tasks and habits as you go.</SheetDescription>
      </SheetHeader>
      <div className="grid flex-1 content-start gap-5 overflow-y-auto p-4">
        <FormError message={error} />
        <Field id="goal-title" label="Goal">
          <Input id="goal-title" autoFocus value={title} maxLength={200} placeholder="Run a half marathon" onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field id="goal-why" label="Why it matters">
          <Textarea id="goal-why" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <Field id="goal-target" label="Target date">
          <DatePicker id="goal-target" value={target} onChange={setTarget} today={todayIn(user.profile.timezone)} weekStartsOn={user.preferences.week_starts_on} />
        </Field>
        <div className="grid gap-2">
          <p className="text-sm font-medium">Milestones</p>
          {milestones.map((m, i) => (
            <div key={i} className="flex items-center gap-2">
              <span className="text-muted-foreground w-4 text-right text-xs tabular-nums">{i + 1}</span>
              <Input
                value={m}
                maxLength={200}
                aria-label={`Milestone ${i + 1}`}
                placeholder={i === 0 ? "Run 5 km without stopping" : "Next checkpoint"}
                onChange={(e) => setMilestones(milestones.map((x, j) => (j === i ? e.target.value : x)))}
              />
              <Button type="button" variant="ghost" size="icon-sm" aria-label={`Remove milestone ${i + 1}`} onClick={() => setMilestones(milestones.filter((_, j) => j !== i))}>
                <X />
              </Button>
            </div>
          ))}
          {milestones.length < 20 && (
            <Button type="button" variant="ghost" size="sm" className="justify-self-start" onClick={() => setMilestones([...milestones, ""])}>
              <Plus /> Add milestone
            </Button>
          )}
        </div>
      </div>
      <SheetFooter className="flex-row justify-end border-t">
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={create.isPending}>
          Create goal
        </Button>
      </SheetFooter>
    </form>
  );
}

export function GoalDetail({ goal, onClose }: { goal: Goal; onClose: () => void }) {
  const user = useCurrentUser();
  const today = todayIn(user.profile.timezone);
  const [title, setTitle] = useState(goal.title);
  const [description, setDescription] = useState(goal.description ?? "");
  const [target, setTarget] = useState<string | null>(goal.target_date);
  const [newMilestone, setNewMilestone] = useState("");
  const [newTask, setNewTask] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const update = useUpdateGoal();
  const remove = useDeleteGoal();
  const addMs = useAddMilestone();
  const updMs = useUpdateMilestone();
  const delMs = useDeleteMilestone();
  const createTask = useCreateTask();
  const tasks = useTasks({ view: "all", goal_id: goal.id });
  const dirty = title !== goal.title || description !== (goal.description ?? "") || target !== goal.target_date;
  const fail = (e: unknown) => toast.error(errorMessage(e));

  const save = () =>
    update.mutate(
      { id: goal.id, body: { title: title.trim() || goal.title, description: description.trim() || null, target_date: target } },
      { onSuccess: () => toast.success("Goal saved"), onError: fail },
    );

  const setStatus = (status: "active" | "completed" | "archived") =>
    update.mutate(
      { id: goal.id, body: { status } },
      {
        onSuccess: () => {
          toast.success(status === "completed" ? "Goal achieved. Nicely done." : status === "archived" ? "Goal archived" : "Goal reopened");
          onClose();
        },
        onError: fail,
      },
    );

  return (
    <div className="flex h-full flex-col">
      <SheetHeader className="border-b">
        <SheetTitle className="sr-only">{goal.title}</SheetTitle>
        <SheetDescription className="sr-only">Goal details</SheetDescription>
        <Input
          value={title}
          maxLength={200}
          aria-label="Goal title"
          onChange={(e) => setTitle(e.target.value)}
          className="font-display h-10 border-none px-0 text-2xl shadow-none focus-visible:ring-0 md:text-2xl"
        />
        <div className="grid gap-1.5 pt-1">
          <Progress value={goal.progress} aria-label={`${goal.progress}% complete`} />
          <p className="text-muted-foreground text-xs">
            {goal.progress}% {goal.progress_source === "items" ? "from milestones and tasks" : "(set manually)"}
          </p>
        </div>
      </SheetHeader>
      <div className="grid flex-1 content-start gap-6 overflow-y-auto p-4">
        {goal.status === "active" && <PlanGoalButton goalId={goal.id} />}
        <div className="grid gap-3">
          <Textarea rows={2} value={description} placeholder="Why it matters" aria-label="Description" onChange={(e) => setDescription(e.target.value)} />
          <Field id="goal-detail-target" label="Target date">
            <DatePicker id="goal-detail-target" value={target} onChange={setTarget} today={today} weekStartsOn={user.preferences.week_starts_on} />
          </Field>
          {dirty && (
            <Button size="sm" className="justify-self-end" onClick={save} disabled={update.isPending}>
              Save changes
            </Button>
          )}
        </div>

        <section className="grid gap-1">
          <h3 className="mb-1 text-sm font-medium">Milestones</h3>
          {goal.milestones.map((m) => (
            <div key={m.id} className="group flex items-center gap-2 py-0.5 text-sm">
              <Checkbox
                id={`ms-${m.id}`}
                checked={!!m.completed_at}
                onCheckedChange={(c) => updMs.mutate({ goalId: goal.id, id: m.id, body: { done: c === true } }, { onError: fail })}
              />
              <label htmlFor={`ms-${m.id}`} className={cn("flex-1", m.completed_at && "text-muted-foreground line-through")}>
                {m.title}
              </label>
              <button
                type="button"
                aria-label={`Delete milestone ${m.title}`}
                onClick={() => delMs.mutate({ goalId: goal.id, id: m.id }, { onError: fail })}
                className="text-muted-foreground hover:text-foreground opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
              >
                <X className="size-3.5" />
              </button>
            </div>
          ))}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!newMilestone.trim()) return;
              addMs.mutate({ goalId: goal.id, title: newMilestone.trim() }, { onSuccess: () => setNewMilestone(""), onError: fail });
            }}
            className="flex items-center gap-2"
          >
            <Plus className="text-muted-foreground size-4" />
            <input
              value={newMilestone}
              maxLength={200}
              onChange={(e) => setNewMilestone(e.target.value)}
              placeholder="Add a milestone"
              aria-label="Add a milestone"
              className="placeholder:text-muted-foreground h-8 flex-1 bg-transparent text-sm outline-none"
            />
          </form>
        </section>

        <section className="grid gap-1">
          <h3 className="mb-1 text-sm font-medium">
            Open tasks{" "}
            {goal.tasks_total > 0 && (
              <span className="text-muted-foreground font-normal">
                ({goal.tasks_done} of {goal.tasks_total} done)
              </span>
            )}
          </h3>
          {tasks.data?.items.map((t) => (
            <p key={t.id} className="flex items-center justify-between gap-2 py-0.5 text-sm">
              <span className="truncate">{t.title}</span>
              {t.due_date && <span className="text-muted-foreground shrink-0 text-xs">{relativeDay(t.due_date, today)}</span>}
            </p>
          ))}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!newTask.trim()) return;
              createTask.mutate(
                { title: newTask.trim(), goal_id: goal.id, subtasks: [] },
                { onSuccess: () => setNewTask(""), onError: fail },
              );
            }}
            className="flex items-center gap-2"
          >
            <Plus className="text-muted-foreground size-4" />
            <input
              value={newTask}
              maxLength={500}
              onChange={(e) => setNewTask(e.target.value)}
              placeholder="Add a task toward this goal"
              aria-label="Add a task toward this goal"
              className="placeholder:text-muted-foreground h-8 flex-1 bg-transparent text-sm outline-none"
            />
          </form>
        </section>

        {goal.progress_source === "manual" && goal.status === "active" && (
          <section className="grid gap-2">
            <label htmlFor="goal-manual" className="text-sm font-medium">
              Progress <span className="text-muted-foreground font-normal">(no milestones or tasks yet)</span>
            </label>
            <input
              id="goal-manual"
              type="range"
              min={0}
              max={100}
              step={5}
              defaultValue={goal.manual_progress}
              onPointerUp={(e) => update.mutate({ id: goal.id, body: { manual_progress: Number((e.target as HTMLInputElement).value) } }, { onError: fail })}
              onKeyUp={(e) => update.mutate({ id: goal.id, body: { manual_progress: Number((e.target as HTMLInputElement).value) } }, { onError: fail })}
              className="accent-foreground"
            />
          </section>
        )}
      </div>
      <SheetFooter className="flex-row flex-wrap items-center border-t">
        <Button variant="ghost" size="icon-sm" aria-label="Delete goal" onClick={() => setConfirmDelete(true)}>
          <Trash2 />
        </Button>
        <div className="ml-auto flex gap-2">
          {goal.status === "active" ? (
            <>
              <Button variant="outline" size="sm" onClick={() => setStatus("archived")}>
                <Archive /> Archive
              </Button>
              <Button size="sm" onClick={() => setStatus("completed")}>
                <Target /> Mark achieved
              </Button>
            </>
          ) : (
            <Button variant="outline" size="sm" onClick={() => setStatus("active")}>
              <RotateCcw /> Reopen
            </Button>
          )}
        </div>
      </SheetFooter>
      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this goal?</AlertDialogTitle>
            <AlertDialogDescription>
              Milestones are deleted. Linked tasks and habits are kept and simply unlinked.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() =>
                remove.mutate(goal.id, {
                  onSuccess: () => {
                    toast.success("Goal deleted");
                    onClose();
                  },
                  onError: fail,
                })
              }
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}


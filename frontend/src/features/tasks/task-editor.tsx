"use client";

import { Plus, Trash2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { DatePicker } from "@/components/common/date-picker";
import { Field, FormError } from "@/components/common/field";
import { RecurrenceSelect } from "@/components/common/recurrence-select";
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
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import { hhmm, todayIn, weekdayIndex } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import type { Priority, Task, TaskCreate } from "@/types";
import {
  useAddSubtask,
  useCreateTask,
  useDeleteSubtask,
  useDeleteTask,
  useUpdateSubtask,
  useUpdateTask,
} from "./api";
import { PRIORITIES, PRIORITY_DOT } from "./priority";

type Draft = {
  title: string;
  description: string;
  priority: Priority;
  due_date: string | null;
  due_time: string;
  recurrence_rule: string | null;
  category: string;
  tags: string;
};

function toDraft(task: Task | null, defaults: Partial<Draft>): Draft {
  return {
    title: task?.title ?? "",
    description: task?.description ?? "",
    priority: task?.priority ?? "medium",
    due_date: task?.due_date ?? defaults.due_date ?? null,
    due_time: hhmm(task?.due_time),
    recurrence_rule: task?.recurrence_rule ?? null,
    category: task?.category ?? "",
    tags: task?.tags.join(", ") ?? "",
  };
}

const parseTags = (s: string) =>
  s
    .split(/[,\s]+/)
    .map((t) => t.replace(/^#/, "").trim())
    .filter(Boolean);

export type EditorState = { mode: "create"; defaults?: Partial<Draft> } | { mode: "edit"; task: Task } | null;

export function TaskEditor({ state, onClose }: { state: EditorState; onClose: () => void }) {
  return (
    <Sheet open={state !== null} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full gap-0 sm:max-w-md">
        {state && (
          <EditorBody
            key={state.mode === "edit" ? state.task.id : "new"}
            task={state.mode === "edit" ? state.task : null}
            defaults={state.mode === "create" ? (state.defaults ?? {}) : {}}
            onClose={onClose}
          />
        )}
      </SheetContent>
    </Sheet>
  );
}

function EditorBody({ task, defaults, onClose }: { task: Task | null; defaults: Partial<Draft>; onClose: () => void }) {
  const user = useCurrentUser();
  const today = todayIn(user.profile.timezone);
  const [draft, setDraft] = useState(() => toDraft(task, defaults));
  const [newSubtasks, setNewSubtasks] = useState<string[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const create = useCreateTask();
  const update = useUpdateTask();
  const remove = useDeleteTask();
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => ({ ...d, [k]: v }));
  const saving = create.isPending || update.isPending;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setErrors({});
    setFormError(null);
    if (!draft.title.trim()) return setErrors({ title: "Give the task a title" });
    if (draft.recurrence_rule && !draft.due_date)
      return setErrors({ due_date: "Pick a first due date for a repeating task" });
    const body = {
      title: draft.title.trim(),
      description: draft.description.trim() || null,
      priority: draft.priority,
      due_date: draft.due_date,
      due_time: draft.due_date && draft.due_time ? draft.due_time : null,
      recurrence_rule: draft.recurrence_rule,
      category: draft.category.trim() || null,
      tags: parseTags(draft.tags),
    } satisfies Partial<TaskCreate>;
    try {
      if (task) {
        await update.mutateAsync({ id: task.id, body });
        toast.success("Task updated");
      } else {
        await create.mutateAsync({ ...body, subtasks: newSubtasks });
        toast.success("Task added");
      }
      onClose();
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length) setErrors(err.fieldErrors);
      setFormError(errorMessage(err));
    }
  }

  async function doDelete() {
    if (!task) return;
    try {
      await remove.mutateAsync(task.id);
      toast.success("Task deleted");
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <form onSubmit={save} className="flex h-full flex-col">
      <SheetHeader className="border-b">
        <SheetTitle>{task ? "Edit task" : "New task"}</SheetTitle>
        <SheetDescription className="sr-only">Task details</SheetDescription>
      </SheetHeader>
      <div className="grid flex-1 content-start gap-5 overflow-y-auto p-4">
        <FormError message={formError} />
        <Field id="task-title" label="Title" error={errors.title}>
          <Input
            id="task-title"
            autoFocus={!task}
            value={draft.title}
            maxLength={500}
            onChange={(e) => set("title", e.target.value)}
            aria-invalid={!!errors.title}
          />
        </Field>
        <Field id="task-notes" label="Notes" error={errors.description}>
          <Textarea
            id="task-notes"
            rows={3}
            value={draft.description}
            onChange={(e) => set("description", e.target.value)}
            placeholder="Add details"
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field id="task-due" label="Due date" error={errors.due_date}>
            <DatePicker
              id="task-due"
              value={draft.due_date}
              onChange={(v) => set("due_date", v)}
              today={today}
              weekStartsOn={user.preferences.week_starts_on}
              aria-invalid={!!errors.due_date}
            />
          </Field>
          <Field id="task-time" label="Time" error={errors.due_time}>
            <Input
              id="task-time"
              type="time"
              disabled={!draft.due_date}
              value={draft.due_time}
              onChange={(e) => set("due_time", e.target.value)}
            />
          </Field>
          <Field id="task-priority" label="Priority">
            <Select value={draft.priority} onValueChange={(v) => set("priority", v as Priority)}>
              <SelectTrigger id="task-priority" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PRIORITIES.map((p) => (
                  <SelectItem key={p.value} value={p.value}>
                    <span className={`size-2 rounded-full ${PRIORITY_DOT[p.value]}`} />
                    {p.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field id="task-repeat" label="Repeat" error={errors.recurrence_rule}>
            <RecurrenceSelect
              id="task-repeat"
              value={draft.recurrence_rule}
              onChange={(v) => set("recurrence_rule", v)}
              weekday={weekdayIndex(draft.due_date ?? today)}
            />
          </Field>
          <Field id="task-category" label="Category" error={errors.category}>
            <Input
              id="task-category"
              value={draft.category}
              maxLength={40}
              placeholder="e.g. Work"
              onChange={(e) => set("category", e.target.value)}
            />
          </Field>
          <Field id="task-tags" label="Tags" error={errors.tags}>
            <Input
              id="task-tags"
              value={draft.tags}
              placeholder="urgent, home"
              onChange={(e) => set("tags", e.target.value)}
            />
          </Field>
        </div>
        {task ? <Subtasks task={task} /> : <DraftSubtasks items={newSubtasks} onChange={setNewSubtasks} />}
      </div>
      <SheetFooter className="flex-row items-center border-t">
        {task && (
          <Button type="button" variant="ghost" size="icon" aria-label="Delete task" onClick={() => setConfirmDelete(true)}>
            <Trash2 />
          </Button>
        )}
        <div className="ml-auto flex gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? "Saving…" : task ? "Save" : "Add task"}
          </Button>
        </div>
      </SheetFooter>
      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this task?</AlertDialogTitle>
            <AlertDialogDescription>
              “{task?.title}” and its subtasks will be removed.
              {task?.recurrence_rule && " Future repeats won't be created."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={doDelete}>
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </form>
  );
}

function SubtaskInput({ onAdd, busy }: { onAdd: (title: string) => Promise<unknown> | void; busy?: boolean }) {
  const [value, setValue] = useState("");
  return (
    <div className="flex items-center gap-2 px-1">
      <Plus className="text-muted-foreground size-4" />
      <input
        value={value}
        maxLength={300}
        disabled={busy}
        aria-label="Add a subtask"
        placeholder="Add a subtask"
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={async (e) => {
          if (e.key !== "Enter") return;
          e.preventDefault();
          const v = value.trim();
          if (!v) return;
          await onAdd(v);
          setValue("");
        }}
        className="placeholder:text-muted-foreground h-8 flex-1 bg-transparent text-sm outline-none"
      />
    </div>
  );
}

function DraftSubtasks({ items, onChange }: { items: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="grid gap-1">
      <p className="text-sm font-medium">Subtasks</p>
      {items.map((s, i) => (
        <div key={`${s}-${i}`} className="flex items-center gap-2 px-1 text-sm">
          <span className="border-muted-foreground/40 size-4 rounded border" />
          <span className="flex-1">{s}</span>
          <button
            type="button"
            aria-label={`Remove ${s}`}
            onClick={() => onChange(items.filter((_, j) => j !== i))}
            className="text-muted-foreground hover:text-foreground"
          >
            <X className="size-3.5" />
          </button>
        </div>
      ))}
      {items.length < 50 && <SubtaskInput onAdd={(t) => onChange([...items, t])} />}
    </div>
  );
}

function Subtasks({ task: initial }: { task: Task }) {
  const [task, setTask] = useState(initial);
  const add = useAddSubtask();
  const upd = useUpdateSubtask();
  const del = useDeleteSubtask();
  const run = async (p: Promise<Task>) => {
    try {
      setTask(await p);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  return (
    <div className="grid gap-1">
      <p className="text-sm font-medium">Subtasks</p>
      {task.subtasks.map((s) => (
        <div key={s.id} className="group flex items-center gap-2 px-1 text-sm">
          <Checkbox
            id={`sub-${s.id}`}
            checked={!!s.completed_at}
            onCheckedChange={(c) => run(upd.mutateAsync({ taskId: task.id, id: s.id, body: { done: c === true } }))}
          />
          <label htmlFor={`sub-${s.id}`} className={s.completed_at ? "text-muted-foreground flex-1 line-through" : "flex-1"}>
            {s.title}
          </label>
          <button
            type="button"
            aria-label={`Delete subtask ${s.title}`}
            onClick={() => run(del.mutateAsync({ taskId: task.id, id: s.id }))}
            className="text-muted-foreground hover:text-foreground opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
          >
            <X className="size-3.5" />
          </button>
        </div>
      ))}
      <SubtaskInput busy={add.isPending} onAdd={(title) => run(add.mutateAsync({ taskId: task.id, title }))} />
    </div>
  );
}

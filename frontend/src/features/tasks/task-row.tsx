"use client";

import { Check, ListChecks, Repeat } from "lucide-react";
import { formatTimeOfDay } from "@/lib/time";
import { relativeDay } from "@/lib/dates";
import { cn } from "@/lib/utils";
import type { Task } from "@/types";
import { PRIORITY_RING } from "./priority";

export function TaskRow({
  task,
  today,
  timeFormat,
  onToggle,
  onOpen,
  pending,
  hideDate,
}: {
  task: Task;
  today: string;
  timeFormat: string;
  onToggle: (task: Task) => void;
  onOpen: (task: Task) => void;
  pending?: boolean;
  hideDate?: boolean;
}) {
  const done = task.status === "done";
  const subDone = task.subtasks.filter((s) => s.completed_at).length;
  const meta: React.ReactNode[] = [];
  if (task.due_date && !hideDate) {
    meta.push(
      <span key="due" className={cn(task.is_overdue && "text-destructive")}>
        {relativeDay(task.due_date, today)}
        {task.due_time && ` ${formatTimeOfDay(task.due_time, timeFormat)}`}
      </span>,
    );
  } else if (task.due_time && hideDate) {
    meta.push(<span key="time">{formatTimeOfDay(task.due_time, timeFormat)}</span>);
  }
  if (task.recurrence_rule) meta.push(<Repeat key="rep" aria-label="Repeats" className="size-3" />);
  if (task.subtasks.length)
    meta.push(
      <span key="sub" className="inline-flex items-center gap-1">
        <ListChecks className="size-3" />
        {subDone}/{task.subtasks.length}
      </span>,
    );
  if (task.category) meta.push(<span key="cat">{task.category}</span>);
  for (const t of task.tags.slice(0, 3)) meta.push(<span key={`t-${t}`}>#{t}</span>);

  return (
    <div
      className={cn(
        "group hover:bg-muted/50 flex items-start gap-3 rounded-lg px-2 py-2 transition-colors",
      )}
    >
      <button
        type="button"
        role="checkbox"
        aria-checked={done}
        aria-label={done ? `Mark "${task.title}" as not done` : `Complete "${task.title}"`}
        disabled={pending}
        onClick={() => onToggle(task)}
        className={cn(
          "mt-0.5 flex size-[18px] shrink-0 items-center justify-center rounded-full border-[1.5px] transition-[background-color,border-color,transform] duration-200 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 active:scale-90",
          done ? "bg-primary border-transparent" : PRIORITY_RING[task.priority],
          !done && "hover:bg-muted",
        )}
      >
        {done && <Check className="text-primary-foreground size-3" strokeWidth={3} />}
      </button>
      <button
        type="button"
        onClick={() => onOpen(task)}
        className="min-w-0 flex-1 rounded text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <span className={cn("block truncate text-sm", done && "text-muted-foreground line-through")}>
          {task.title}
        </span>
        {meta.length > 0 && (
          <span className="text-muted-foreground mt-0.5 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-xs">
            {meta}
          </span>
        )}
      </button>
    </div>
  );
}

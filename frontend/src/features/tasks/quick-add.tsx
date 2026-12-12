"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { errorMessage } from "@/lib/errors";
import type { Priority } from "@/types";
import { useCreateTask } from "./api";

const PRIORITY_TOKENS: Record<string, Priority> = {
  "!1": "critical",
  "!critical": "critical",
  "!2": "high",
  "!high": "high",
  "!3": "medium",
  "!medium": "medium",
  "!4": "low",
  "!low": "low",
};

/** "Call bank #finance !high" → title, tags and priority. Natural language comes with the assistant. */
export function parseQuickAdd(input: string) {
  const tags: string[] = [];
  let priority: Priority | undefined;
  const words = input.split(/\s+/).filter((w) => {
    const lower = w.toLowerCase();
    if (PRIORITY_TOKENS[lower]) {
      priority = PRIORITY_TOKENS[lower];
      return false;
    }
    if (/^#[\p{L}\p{N}_-]+$/u.test(w)) {
      tags.push(lower.slice(1));
      return false;
    }
    return true;
  });
  return { title: words.join(" ").trim(), tags, priority };
}

export function QuickAdd({ dueDate, placeholder }: { dueDate: string | null; placeholder: string }) {
  const [value, setValue] = useState("");
  const create = useCreateTask();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const parsed = parseQuickAdd(value);
    if (!parsed.title) return;
    // Clear straight away so the next task can be typed while this one saves.
    setValue("");
    try {
      await create.mutateAsync({ ...parsed, due_date: dueDate, subtasks: [] });
    } catch (err) {
      setValue((current) => current || value);
      toast.error(errorMessage(err));
    }
  }

  return (
    <form
      onSubmit={submit}
      className="focus-within:border-ring/60 focus-within:ring-ring/20 flex items-center gap-3 rounded-lg border border-dashed px-3 transition-colors focus-within:border-solid focus-within:ring-3"
    >
      <Plus className="text-muted-foreground size-4" />
      <input
        value={value}
        onChange={(e) => setValue(e.target.value)}
        aria-label="Add a task"
        placeholder={placeholder}
        maxLength={500}
        className="placeholder:text-muted-foreground h-10 flex-1 bg-transparent text-sm outline-none"
      />
      {value && <span className="text-muted-foreground hidden text-xs sm:inline">#tag  !high  ↵</span>}
    </form>
  );
}

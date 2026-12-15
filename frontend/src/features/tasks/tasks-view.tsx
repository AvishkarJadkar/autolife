"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCheck, CircleCheckBig, Filter, ListTodo, Plus, Search, Sun, X } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { EmptyState, ErrorState } from "@/components/common/empty-state";
import { Page, PageHeader } from "@/components/common/page";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { addDays, relativeDay, todayIn } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { Task, TaskView } from "@/types";
import { useCompleteTask, useReopenTask, useTaskCounts, useTaskFacets, useTasks } from "./api";
import { PRIORITIES } from "./priority";
import { QuickAdd } from "./quick-add";
import { TaskEditor, type EditorState } from "./task-editor";
import { TaskRow } from "./task-row";
import { useDebounced } from "@/hooks/use-debounced";

const VIEWS: { id: TaskView; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "upcoming", label: "Upcoming" },
  { id: "all", label: "All" },
  { id: "overdue", label: "Overdue" },
  { id: "completed", label: "Completed" },
];

export function TasksView() {
  const user = useCurrentUser();
  const tz = user.profile.timezone;
  const today = todayIn(tz);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const view = (VIEWS.find((v) => v.id === params.get("view"))?.id ?? "today") as TaskView;
  const openTaskId = params.get("task");

  const [q, setQ] = useState("");
  const [priority, setPriority] = useState("");
  const [tag, setTag] = useState("");
  const [category, setCategory] = useState("");
  const debouncedQ = useDebounced(q.trim(), 250);
  const [editor, setEditor] = useState<EditorState>(null);
  const [pendingIds, setPendingIds] = useState<Set<string>>(new Set());

  const filters = { view, q: debouncedQ, priority, tag, category };
  const tasks = useTasks(filters);
  const counts = useTaskCounts();
  const facets = useTaskFacets();
  const complete = useCompleteTask();
  const reopen = useReopenTask();

  // Deep link from a notification: /tasks?task=<id>
  const linked = useQuery({
    queryKey: ["tasks", "one", openTaskId],
    queryFn: () => api<Task>(`/tasks/${openTaskId}`),
    enabled: !!openTaskId,
  });
  const linkedEditor: EditorState =
    openTaskId && linked.data && !editor ? { mode: "edit", task: linked.data } : null;

  function setParam(key: string, value: string | null) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    router.replace(`${pathname}${next.size ? `?${next}` : ""}`, { scroll: false });
  }

  const filtered = !!(debouncedQ || priority || tag || category);
  const clearFilters = () => {
    setQ("");
    setPriority("");
    setTag("");
    setCategory("");
  };

  async function toggle(task: Task) {
    setPendingIds((s) => new Set(s).add(task.id));
    try {
      if (task.status === "done") {
        await reopen.mutateAsync(task.id);
      } else {
        const res = await complete.mutateAsync(task.id);
        const next = res.next_task;
        toast.success(
          next?.due_date ? `Done. Next one ${relativeDay(next.due_date, today).toLowerCase()}.` : "Task completed",
          {
            action: {
              label: "Undo",
              onClick: () =>
                reopen.mutate(task.id, { onError: (e) => toast.error(errorMessage(e)) }),
            },
          },
        );
      }
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setPendingIds((s) => {
        const n = new Set(s);
        n.delete(task.id);
        return n;
      });
    }
  }

  const groups = useMemo(() => groupTasks(view, tasks.data?.items ?? [], today), [view, tasks.data, today]);
  const quickAddDue = view === "today" ? today : view === "upcoming" ? addDays(today, 1) : null;

  return (
    <Page>
      <PageHeader
        title="Tasks"
        actions={
          <Button onClick={() => setEditor({ mode: "create", defaults: { due_date: quickAddDue } })}>
            <Plus /> New task
          </Button>
        }
      />

      <nav aria-label="Task views" className="border-hairline mb-6 flex gap-1 overflow-x-auto border-b [scrollbar-width:none]">
        {VIEWS.map((v) => {
          const count = counts.data?.[v.id];
          const active = v.id === view;
          return (
            <button
              key={v.id}
              type="button"
              aria-current={active ? "page" : undefined}
              onClick={() => setParam("view", v.id === "today" ? null : v.id)}
              className={cn(
                "relative -mb-px flex items-center gap-1.5 border-b-2 px-3 pb-2.5 text-sm whitespace-nowrap transition-colors",
                active
                  ? "border-brand text-foreground font-medium"
                  : "text-muted-foreground hover:text-foreground border-transparent",
              )}
            >
              {v.label}
              {count !== undefined && v.id !== "completed" && count > 0 && (
                <span
                  className={cn(
                    "rounded-full px-1.5 text-xs tabular-nums",
                    v.id === "overdue" ? "bg-destructive/10 text-destructive" : "bg-muted",
                  )}
                >
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="mb-4 flex gap-2">
        <div className="relative flex-1">
          <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2" />
          <Input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search tasks"
            aria-label="Search tasks"
            className="pl-8"
          />
        </div>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" aria-label="Filter tasks">
              <Filter />
              <span className="hidden sm:inline">Filter</span>
              {(priority || tag || category) && <span className="bg-foreground size-1.5 rounded-full" />}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel>Priority</DropdownMenuLabel>
            <DropdownMenuRadioGroup value={priority} onValueChange={setPriority}>
              <DropdownMenuRadioItem value="">Any</DropdownMenuRadioItem>
              {PRIORITIES.map((p) => (
                <DropdownMenuRadioItem key={p.value} value={p.value}>
                  {p.label}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
            {!!facets.data?.categories.length && (
              <>
                <DropdownMenuSeparator />
                <DropdownMenuLabel>Category</DropdownMenuLabel>
                <DropdownMenuRadioGroup value={category} onValueChange={setCategory}>
                  <DropdownMenuRadioItem value="">Any</DropdownMenuRadioItem>
                  {facets.data.categories.map((c) => (
                    <DropdownMenuRadioItem key={c} value={c}>
                      {c}
                    </DropdownMenuRadioItem>
                  ))}
                </DropdownMenuRadioGroup>
              </>
            )}
            {!!facets.data?.tags.length && (
              <>
                <DropdownMenuSeparator />
                <DropdownMenuLabel>Tag</DropdownMenuLabel>
                <DropdownMenuRadioGroup value={tag} onValueChange={setTag}>
                  <DropdownMenuRadioItem value="">Any</DropdownMenuRadioItem>
                  {facets.data.tags.map((t) => (
                    <DropdownMenuRadioItem key={t} value={t}>
                      #{t}
                    </DropdownMenuRadioItem>
                  ))}
                </DropdownMenuRadioGroup>
              </>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {filtered && (
        <div className="text-muted-foreground mb-3 flex items-center gap-2 text-xs">
          <span>
            {tasks.data ? `${tasks.data.total} matching` : "Filtering"}
            {priority && `, ${priority}`}
            {category && `, ${category}`}
            {tag && `, #${tag}`}
          </span>
          <button type="button" onClick={clearFilters} className="hover:text-foreground inline-flex items-center gap-0.5">
            <X className="size-3" /> Clear
          </button>
        </div>
      )}

      {view !== "completed" && view !== "overdue" && (
        <div className="mb-4">
          <QuickAdd
            dueDate={quickAddDue}
            placeholder={view === "today" ? "Add a task for today" : view === "upcoming" ? "Add a task for tomorrow" : "Add a task"}
          />
        </div>
      )}

      {tasks.isPending ? (
        <div className="grid gap-3 px-2 py-2">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="flex items-center gap-3">
              <Skeleton className="size-[18px] rounded-full" />
              <Skeleton className="h-4" style={{ width: `${55 - i * 8}%` }} />
            </div>
          ))}
        </div>
      ) : tasks.isError ? (
        <ErrorState message={errorMessage(tasks.error)} onRetry={() => tasks.refetch()} />
      ) : groups.length === 0 ? (
        filtered ? (
          <EmptyState icon={Search} title="No matching tasks" description="Try a different search or clear the filters." />
        ) : (
          <ViewEmpty view={view} />
        )
      ) : (
        <div className="grid gap-6">
          {groups.map((g) => (
            <section key={g.key} aria-label={g.label ?? undefined}>
              {g.label && (
                <h2
                  className={cn(
                    "mb-1 px-2 text-xs font-medium",
                    g.tone === "danger" ? "text-destructive" : "text-muted-foreground",
                  )}
                >
                  {g.label}
                  <span className="ml-1.5 tabular-nums opacity-70">{g.tasks.length}</span>
                </h2>
              )}
              <div className="stagger grid">
                {g.tasks.map((t) => (
                  <TaskRow
                    key={t.id}
                    task={t}
                    today={today}
                    timeFormat={user.preferences.time_format}
                    hideDate={g.hideDate}
                    pending={pendingIds.has(t.id)}
                    onToggle={toggle}
                    onOpen={(task) => setEditor({ mode: "edit", task })}
                  />
                ))}
              </div>
            </section>
          ))}
          {tasks.data && tasks.data.total > tasks.data.items.length && (
            <p className="text-muted-foreground px-2 text-xs">
              Showing {tasks.data.items.length} of {tasks.data.total}. Narrow it down with search or filters.
            </p>
          )}
        </div>
      )}

      <TaskEditor
        state={editor ?? linkedEditor}
        onClose={() => {
          setEditor(null);
          if (openTaskId) setParam("task", null);
        }}
      />
    </Page>
  );
}

type Group = { key: string; label: string | null; tasks: Task[]; tone?: "danger"; hideDate?: boolean };

function groupTasks(view: TaskView, tasks: Task[], today: string): Group[] {
  if (!tasks.length) return [];
  if (view === "today") {
    const overdue = tasks.filter((t) => t.is_overdue);
    const rest = tasks.filter((t) => !t.is_overdue);
    return [
      ...(overdue.length ? [{ key: "overdue", label: "Overdue", tasks: overdue, tone: "danger" as const }] : []),
      ...(rest.length ? [{ key: "today", label: overdue.length ? "Today" : null, tasks: rest, hideDate: true }] : []),
    ];
  }
  if (view === "upcoming") {
    const byDay = new Map<string, Task[]>();
    for (const t of tasks) {
      const k = t.due_date ?? "";
      byDay.set(k, [...(byDay.get(k) ?? []), t]);
    }
    return [...byDay.entries()].map(([day, ts]) => ({
      key: day,
      label: relativeDay(day, today),
      tasks: ts,
      hideDate: true,
    }));
  }
  return [{ key: view, label: null, tasks }];
}

function ViewEmpty({ view }: { view: TaskView }) {
  switch (view) {
    case "today":
      return <EmptyState icon={Sun} title="Nothing due today" description="Add a task above, or enjoy the space." />;
    case "upcoming":
      return <EmptyState icon={ListTodo} title="Nothing scheduled ahead" description="Tasks with future due dates show up here." />;
    case "overdue":
      return <EmptyState icon={CheckCheck} title="You're all caught up" description="No overdue tasks." />;
    case "completed":
      return <EmptyState icon={CircleCheckBig} title="No completed tasks yet" description="Finished tasks are kept here." />;
    default:
      return <EmptyState icon={ListTodo} figure="drawer" title="No open tasks" description="Add your first task above." />;
  }
}

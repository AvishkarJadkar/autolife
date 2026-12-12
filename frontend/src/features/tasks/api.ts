"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  Page,
  Task,
  TaskCompleteResult,
  TaskCounts,
  TaskCreate,
  TaskFacets,
  TaskUpdate,
  TaskView,
} from "@/types";

export type TaskFilters = {
  view: TaskView;
  q?: string;
  priority?: string;
  tag?: string;
  category?: string;
  goal_id?: string;
};

function qs(params: Record<string, string | number | undefined | null>) {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  const str = s.toString();
  return str ? `?${str}` : "";
}

export const taskKeys = {
  all: ["tasks"] as const,
  list: (f: TaskFilters) => ["tasks", "list", f] as const,
  counts: ["tasks", "counts"] as const,
  facets: ["tasks", "facets"] as const,
};

export function useTasks(filters: TaskFilters) {
  return useQuery({
    queryKey: taskKeys.list(filters),
    queryFn: () => api<Page<Task>>(`/tasks${qs({ ...filters, limit: 200 })}`),
    placeholderData: keepPreviousData,
  });
}

export function useTaskCounts() {
  return useQuery({ queryKey: taskKeys.counts, queryFn: () => api<TaskCounts>("/tasks/counts") });
}

export function useTaskFacets() {
  return useQuery({ queryKey: taskKeys.facets, queryFn: () => api<TaskFacets>("/tasks/facets") });
}

/** Everything that shows tasks (lists, counts, dashboard, goal progress). */
export function useInvalidateTasks() {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: taskKeys.all }),
      qc.invalidateQueries({ queryKey: ["today"] }),
      qc.invalidateQueries({ queryKey: ["goals"] }),
    ]);
}

function useTaskMutation<V, R>(fn: (v: V) => Promise<R>) {
  const invalidate = useInvalidateTasks();
  return useMutation({ mutationFn: fn, onSettled: invalidate });
}

export const useCreateTask = () =>
  useTaskMutation((body: TaskCreate) => api<Task>("/tasks", { method: "POST", body }));

export const useUpdateTask = () =>
  useTaskMutation(({ id, body }: { id: string; body: TaskUpdate }) =>
    api<Task>(`/tasks/${id}`, { method: "PATCH", body }),
  );

export const useDeleteTask = () =>
  useTaskMutation((id: string) => api(`/tasks/${id}`, { method: "DELETE" }));

export const useCompleteTask = () =>
  useTaskMutation((id: string) => api<TaskCompleteResult>(`/tasks/${id}/complete`, { method: "POST" }));

export const useReopenTask = () =>
  useTaskMutation((id: string) => api<Task>(`/tasks/${id}/reopen`, { method: "POST" }));

export const useAddSubtask = () =>
  useTaskMutation(({ taskId, title }: { taskId: string; title: string }) =>
    api<Task>(`/tasks/${taskId}/subtasks`, { method: "POST", body: { title } }),
  );

export const useUpdateSubtask = () =>
  useTaskMutation(
    ({ taskId, id, body }: { taskId: string; id: string; body: { title?: string; done?: boolean } }) =>
      api<Task>(`/tasks/${taskId}/subtasks/${id}`, { method: "PATCH", body }),
  );

export const useDeleteSubtask = () =>
  useTaskMutation(({ taskId, id }: { taskId: string; id: string }) =>
    api<Task>(`/tasks/${taskId}/subtasks/${id}`, { method: "DELETE" }),
  );

export { qs };

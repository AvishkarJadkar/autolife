"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Goal, GoalCreate, GoalUpdate, Habit, HabitCreate, HabitUpdate, TodayOverview } from "@/types";

export const goalKeys = {
  all: ["goals"] as const,
  list: (status: string) => ["goals", "list", status] as const,
  habits: ["habits"] as const,
};

export const useGoals = (status: "active" | "completed" | "archived") =>
  useQuery({ queryKey: goalKeys.list(status), queryFn: () => api<Goal[]>(`/goals?status=${status}`) });

export const useHabits = () => useQuery({ queryKey: goalKeys.habits, queryFn: () => api<Habit[]>("/habits") });

function useInvalidate() {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: goalKeys.all }),
      qc.invalidateQueries({ queryKey: goalKeys.habits }),
      qc.invalidateQueries({ queryKey: ["today"] }),
    ]);
}

function useM<V, R>(fn: (v: V) => Promise<R>) {
  const invalidate = useInvalidate();
  return useMutation({ mutationFn: fn, onSettled: invalidate });
}

export const useCreateGoal = () => useM((body: GoalCreate) => api<Goal>("/goals", { method: "POST", body }));
export const useUpdateGoal = () =>
  useM(({ id, body }: { id: string; body: GoalUpdate }) => api<Goal>(`/goals/${id}`, { method: "PATCH", body }));
export const useDeleteGoal = () => useM((id: string) => api(`/goals/${id}`, { method: "DELETE" }));
export const useAddMilestone = () =>
  useM(({ goalId, title, due_date }: { goalId: string; title: string; due_date?: string | null }) =>
    api<Goal>(`/goals/${goalId}/milestones`, { method: "POST", body: { title, due_date } }),
  );
export const useUpdateMilestone = () =>
  useM(({ goalId, id, body }: { goalId: string; id: string; body: { title?: string; done?: boolean } }) =>
    api<Goal>(`/goals/${goalId}/milestones/${id}`, { method: "PATCH", body }),
  );
export const useDeleteMilestone = () =>
  useM(({ goalId, id }: { goalId: string; id: string }) =>
    api<Goal>(`/goals/${goalId}/milestones/${id}`, { method: "DELETE" }),
  );

export const useCreateHabit = () => useM((body: HabitCreate) => api<Habit>("/habits", { method: "POST", body }));
export const useUpdateHabit = () =>
  useM(({ id, body }: { id: string; body: HabitUpdate }) => api<Habit>(`/habits/${id}`, { method: "PATCH", body }));
export const useDeleteHabit = () => useM((id: string) => api(`/habits/${id}`, { method: "DELETE" }));

/** Check or uncheck a day. Updates the cached habit straight from the response. */
export function useToggleHabitDay() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, day, done }: { id: string; day: string; done: boolean }) =>
      api<Habit>(`/habits/${id}/logs/${day}`, { method: done ? "PUT" : "DELETE" }),
    // Home's tick shows at once; a refusal puts it back.
    onMutate: async ({ id, day, done }) => {
      await qc.cancelQueries({ queryKey: ["today"] });
      const before = qc.getQueryData<TodayOverview>(["today"]);
      if (before?.date === day) {
        qc.setQueryData<TodayOverview>(["today"], {
          ...before,
          habits: before.habits.map((h) => (h.id === id ? { ...h, done_today: done } : h)),
        });
      }
      return { before };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.before) qc.setQueryData(["today"], ctx.before);
    },
    onSuccess: (habit) =>
      qc.setQueryData<Habit[]>(goalKeys.habits, (old) => old?.map((h) => (h.id === habit.id ? habit : h))),
    onSettled: () => qc.invalidateQueries({ queryKey: ["today"] }),
  });
}

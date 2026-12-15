"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  AutomationKind,
  AutomationRun,
  AutomationRunBrief,
  AutomationSchedule,
  AutomationWorkflow,
  WorkerStatus,
} from "@/types";

export const automationKeys = {
  all: ["automations"] as const,
  workflows: ["automations", "workflows"] as const,
  runs: ["automations", "runs"] as const,
  run: (id: string) => ["automations", "run", id] as const,
  worker: ["automations", "worker"] as const,
};

const ACTIVE = new Set(["queued", "running"]);

export function isActive(status: string) {
  return ACTIVE.has(status);
}

/** Whether a background worker is running; checked every 10 s while a page that needs it is open. */
export function useWorkerStatus() {
  return useQuery({
    queryKey: automationKeys.worker,
    queryFn: () => api<WorkerStatus>("/automations/worker"),
    refetchInterval: 10_000,
  });
}

export function useWorkflows() {
  return useQuery({
    queryKey: automationKeys.workflows,
    queryFn: () => api<AutomationWorkflow[]>("/automations"),
    // While a run is executing, keep the cards' "last run" fresh.
    refetchInterval: (q) => (q.state.data?.some((w) => w.last_run && isActive(w.last_run.status)) ? 2500 : false),
  });
}

export function useRuns() {
  return useQuery({
    queryKey: automationKeys.runs,
    queryFn: () => api<AutomationRunBrief[]>("/automations/runs?limit=30"),
    refetchInterval: (q) => (q.state.data?.some((r) => isActive(r.status)) ? 2500 : false),
  });
}

/** Run detail; polls while the worker is executing it so steps tick by live. */
export function useRun(id: string | null) {
  return useQuery({
    queryKey: automationKeys.run(id ?? ""),
    queryFn: () => api<AutomationRun>(`/automations/runs/${id}`),
    enabled: !!id,
    refetchInterval: (q) => (q.state.data && isActive(q.state.data.status) ? 1500 : false),
  });
}

function useInvalidate() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: automationKeys.all });
}

export function useUpdateWorkflow() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ kind, ...body }: { kind: AutomationKind; enabled?: boolean; schedule?: AutomationSchedule }) =>
      api<AutomationWorkflow>(`/automations/${kind}`, { method: "PATCH", body }),
    onSettled: invalidate,
  });
}

export function useRunWorkflow() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ kind, goalId }: { kind: AutomationKind; goalId?: string }) =>
      api<AutomationRun>(`/automations/${kind}/run`, {
        method: "POST",
        body: goalId ? { goal_id: goalId } : undefined,
      }),
    onSettled: invalidate,
  });
}

/** Answer a waiting run's questions (or skip them); the run then continues in the worker. */
export function useAnswerRun() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ id, answers, skip }: { id: string; answers?: string[]; skip?: boolean }) =>
      api<AutomationRun>(`/automations/runs/${id}/answer`, {
        method: "POST",
        body: { answers: answers ?? [], skip: !!skip },
      }),
    onSettled: invalidate,
  });
}

export function useCancelRun() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => api<AutomationRun>(`/automations/runs/${id}/cancel`, { method: "POST" }),
    onSettled: invalidate,
  });
}

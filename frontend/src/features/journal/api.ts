"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { JournalCreate, JournalEntry, JournalStats, JournalUpdate, Page } from "@/types";
import { qs } from "@/features/tasks/api";

export type JournalFilters = { q?: string; tag?: string };

export const journalKeys = {
  all: ["journal"] as const,
  list: (f: JournalFilters) => ["journal", "list", f] as const,
  entry: (id: string) => ["journal", "entry", id] as const,
  tags: ["journal", "tags"] as const,
  stats: ["journal", "stats"] as const,
};

export function useJournal(filters: JournalFilters) {
  return useQuery({
    queryKey: journalKeys.list(filters),
    queryFn: () => api<Page<JournalEntry>>(`/journal${qs({ ...filters, limit: 100 })}`),
    placeholderData: keepPreviousData,
  });
}

export const useJournalEntry = (id: string | null) =>
  useQuery({ queryKey: journalKeys.entry(id ?? ""), queryFn: () => api<JournalEntry>(`/journal/${id}`), enabled: !!id });

export const useJournalTags = () => useQuery({ queryKey: journalKeys.tags, queryFn: () => api<string[]>("/journal/tags") });

export const useJournalStats = () =>
  useQuery({ queryKey: journalKeys.stats, queryFn: () => api<JournalStats>("/journal/stats?days=30") });

function useJournalMutation<V, R>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSettled: () =>
      Promise.all([qc.invalidateQueries({ queryKey: journalKeys.all }), qc.invalidateQueries({ queryKey: ["today"] })]),
  });
}

export const useCreateEntry = () =>
  useJournalMutation((body: JournalCreate) => api<JournalEntry>("/journal", { method: "POST", body }));
export const useUpdateEntry = () =>
  useJournalMutation(({ id, body }: { id: string; body: JournalUpdate }) =>
    api<JournalEntry>(`/journal/${id}`, { method: "PATCH", body }),
  );
export const useDeleteEntry = () => useJournalMutation((id: string) => api(`/journal/${id}`, { method: "DELETE" }));

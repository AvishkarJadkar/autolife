"use client";

import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { EmailView, SendEmail, Task, ThreadDetail, ThreadList, ThreadSummaryText } from "@/types";

export const emailKeys = {
  all: ["email"] as const,
  list: (view: EmailView, q: string) => ["email", "threads", view, q] as const,
  thread: (id: string) => ["email", "thread", id] as const,
};

export function useThreads(view: EmailView, q: string, enabled: boolean) {
  return useInfiniteQuery({
    queryKey: emailKeys.list(view, q),
    enabled,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ view });
      if (q) params.set("q", q);
      if (pageParam) params.set("page_token", pageParam);
      return api<ThreadList>(`/email/threads?${params}`);
    },
    getNextPageParam: (last) => last.next_page_token,
    placeholderData: keepPreviousData,
    // Gmail is the source of truth; refetch on focus, but don't hammer it.
    staleTime: 60_000,
  });
}

export function useThread(id: string | null) {
  return useQuery({
    queryKey: emailKeys.thread(id ?? ""),
    enabled: !!id,
    queryFn: () => api<ThreadDetail>(`/email/threads/${id}`),
    staleTime: 60_000,
  });
}

/** Starts loading a thread when the pointer rests on it, so opening it feels instant. */
export function usePrefetchThread() {
  const qc = useQueryClient();
  return (id: string) =>
    qc.prefetchQuery({
      queryKey: emailKeys.thread(id),
      queryFn: () => api<ThreadDetail>(`/email/threads/${id}`),
      staleTime: 60_000,
    });
}

export function useSummarizeThread() {
  return useMutation({
    mutationFn: ({ id, refresh = false }: { id: string; refresh?: boolean }) =>
      api<ThreadSummaryText>(`/email/threads/${id}/summary${refresh ? "?refresh=true" : ""}`, { method: "POST" }),
  });
}

export function useEmailToTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; due_date?: string | null; priority?: Task["priority"] | null }) =>
      api<Task>(`/email/threads/${id}/task`, { method: "POST", body }),
    onSettled: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
}

/** Sends an email the user wrote. (The assistant's drafts go through approvals instead.) */
export function useSendEmail() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: SendEmail) => api<{ id: string; thread_id: string }>("/email/send", { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: emailKeys.all }),
  });
}

type ThreadPages = { pages: ThreadList[]; pageParams: unknown[] };

/** Marks a thread read/unread in Gmail; the inbox lists update immediately. */
export function useSetUnread() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, unread }: { id: string; unread: boolean }) =>
      api<{ unread: boolean; synced_to_gmail: boolean }>(`/email/threads/${id}/read`, {
        method: "POST",
        body: { unread },
      }),
    onMutate: ({ id, unread }) => {
      qc.setQueriesData<ThreadPages>({ queryKey: ["email", "threads"] }, (data) =>
        data
          ? {
              ...data,
              pages: data.pages.map((p) => ({
                ...p,
                items: p.items.map((t) => (t.id === id ? { ...t, unread } : t)),
              })),
            }
          : data,
      );
    },
  });
}

/** Whether any loaded list shows this thread as unread (unknown counts as unread). */
export function useIsUnread(id: string): () => boolean {
  const qc = useQueryClient();
  return () => {
    const lists = qc.getQueriesData<ThreadPages>({ queryKey: ["email", "threads"] });
    const copies = lists.flatMap(([, d]) => d?.pages.flatMap((p) => p.items.filter((t) => t.id === id)) ?? []);
    return copies.length === 0 || copies.some((t) => t.unread);
  };
}

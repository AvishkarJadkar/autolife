"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Approval, AssistantStatus, Briefing, Conversation, ConversationDetail } from "@/types";

export const assistantKeys = {
  status: ["assistant", "status"] as const,
  conversations: (q: string) => ["assistant", "conversations", q] as const,
  conversation: (id: string) => ["assistant", "conversation", id] as const,
  approvals: ["approvals", "pending"] as const,
  briefing: ["assistant", "briefing"] as const,
};

export function useAssistantStatus() {
  return useQuery({
    queryKey: assistantKeys.status,
    queryFn: () => api<AssistantStatus>("/assistant/status"),
    staleTime: 5 * 60_000,
  });
}

export function useConversations(q: string) {
  return useQuery({
    queryKey: assistantKeys.conversations(q),
    queryFn: () => api<Conversation[]>(`/assistant/conversations${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  });
}

export function useConversation(id: string | null) {
  return useQuery({
    queryKey: assistantKeys.conversation(id ?? ""),
    queryFn: () => api<ConversationDetail>(`/assistant/conversations/${id}`),
    enabled: !!id,
  });
}

export function useCreateConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<Conversation>("/assistant/conversations", { method: "POST", body: {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["assistant", "conversations"] }),
  });
}

export function useRenameConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      api<Conversation>(`/assistant/conversations/${id}`, { method: "PATCH", body: { title } }),
    onSettled: () => qc.invalidateQueries({ queryKey: ["assistant"] }),
  });
}

export function useDeleteConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api(`/assistant/conversations/${id}`, { method: "DELETE" }),
    onSettled: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["assistant", "conversations"] }),
        qc.invalidateQueries({ queryKey: ["approvals"] }),
      ]),
  });
}

export function usePendingApprovals() {
  return useQuery({
    queryKey: assistantKeys.approvals,
    queryFn: () => api<Approval[]>("/approvals?status=pending"),
  });
}

/** Approve / decline. Results change real data, so refresh everything that may show it. */
export function useDecideApproval() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approve" | "reject" }) =>
      api<Approval>(`/approvals/${id}/${decision}`, { method: "POST" }),
    onSettled: () => qc.invalidateQueries(),
  });
}

export function useBriefing(enabled: boolean) {
  return useQuery({
    queryKey: assistantKeys.briefing,
    queryFn: () => api<Briefing>("/assistant/briefing"),
    enabled,
    staleTime: 30 * 60_000,
    retry: false,
  });
}

export function useRefreshBriefing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<Briefing>("/assistant/briefing?refresh=true"),
    onSuccess: (data) => qc.setQueryData(assistantKeys.briefing, data),
  });
}

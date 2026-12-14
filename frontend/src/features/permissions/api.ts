"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { ActivityCategory, ActivityPage, PermissionChange, PermissionMode, Permissions } from "@/types";

export const permissionKeys = {
  all: ["permissions"] as const,
  activity: (category: ActivityCategory | "all", actor: string) => ["activity", category, actor] as const,
};

export function usePermissions() {
  return useQuery({ queryKey: permissionKeys.all, queryFn: () => api<Permissions>("/permissions") });
}

function useRefresh() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: permissionKeys.all });
    qc.invalidateQueries({ queryKey: ["activity"] });
    // Turning an action off can withdraw approvals and block automations.
    qc.invalidateQueries({ queryKey: ["approvals"] });
    qc.invalidateQueries({ queryKey: ["automations"] });
  };
}

export function useSetToolPermission() {
  const refresh = useRefresh();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ name, mode }: { name: string; mode: PermissionMode }) =>
      api<PermissionChange>(`/permissions/tools/${name}`, { method: "PUT", body: { mode } }),
    onSuccess: (res) => {
      qc.setQueryData<Permissions>(permissionKeys.all, (old) =>
        old ? { ...old, tools: old.tools.map((t) => (t.name === res.tool.name ? res.tool : t)) } : old,
      );
      refresh();
    },
  });
}

export function useResetPermissions() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: () => api<Permissions>("/permissions/reset", { method: "POST" }),
    onSuccess: refresh,
  });
}

export function useActivity(category: ActivityCategory | "all", actor: "all" | "user" | "assistant" | "system") {
  return useInfiniteQuery({
    queryKey: permissionKeys.activity(category, actor),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => {
      const q = new URLSearchParams({ limit: "40" });
      if (category !== "all") q.set("category", category);
      if (actor !== "all") q.set("actor", actor);
      if (pageParam) q.set("cursor", pageParam);
      return api<ActivityPage>(`/activity?${q}`);
    },
    getNextPageParam: (last) => last.next_cursor,
  });
}

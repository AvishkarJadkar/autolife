"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api, isUnauthenticated } from "@/lib/api";
import type { PreferencesUpdate, ProfileUpdate, User } from "@/types";

export const meKey = ["me"] as const;

export function useMe() {
  return useQuery({ queryKey: meKey, queryFn: () => api<User>("/auth/me") });
}

function useUserMutation<TVars>(fn: (vars: TVars) => Promise<User>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (user) => qc.setQueryData(meKey, user),
  });
}

export function useUpdateProfile() {
  return useUserMutation((body: ProfileUpdate) =>
    api<User>("/me/profile", { method: "PATCH", body }),
  );
}

export function useUpdatePreferences() {
  return useUserMutation((body: PreferencesUpdate) =>
    api<User>("/me/preferences", { method: "PATCH", body }),
  );
}

export function useCompleteOnboarding() {
  return useUserMutation(() => api<User>("/me/onboarding/complete", { method: "POST" }));
}

export function useLogout() {
  const qc = useQueryClient();
  const router = useRouter();
  return useMutation({
    mutationFn: async () => {
      try {
        await api("/auth/logout", { method: "POST" });
      } catch (e) {
        // Already signed out server-side: treat as success.
        if (!isUnauthenticated(e)) throw e;
      }
    },
    onSuccess: () => {
      qc.clear();
      router.replace("/login");
    },
  });
}

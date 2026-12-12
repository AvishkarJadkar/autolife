"use client";

import { useTheme } from "next-themes";
import { toast } from "sonner";
import { useUpdatePreferences } from "@/hooks/use-user";
import type { Theme } from "@/types";

/** Applies a theme instantly and persists it to the user's preferences. */
export function useThemePreference() {
  const { setTheme } = useTheme();
  const update = useUpdatePreferences();
  return (theme: Theme) => {
    setTheme(theme);
    update.mutate({ theme }, { onError: () => toast.error("Couldn't save your theme preference") });
  };
}

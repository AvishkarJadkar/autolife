"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { api } from "@/lib/api";
import type { CalendarSyncResult, GoogleFeature, Integrations } from "@/types";

export const integrationKeys = { all: ["integrations"] as const };

export function useIntegrations() {
  return useQuery({ queryKey: integrationKeys.all, queryFn: () => api<Integrations>("/integrations") });
}

/** The Google account if `feature` is connected and usable, plus the overall query state. */
export function useGoogleFeature(feature: GoogleFeature) {
  const q = useIntegrations();
  const google = q.data?.google;
  const account = google?.account ?? null;
  const connected = !!account && account.features.includes(feature) && account.status === "active";
  return { ...q, google, account, connected };
}

export function useConnectGoogle() {
  return useMutation({
    mutationFn: (features: GoogleFeature[]) =>
      api<{ authorization_url: string }>("/integrations/google/connect", { method: "POST", body: { features } }),
    // Google's consent screen is a full-page navigation; it returns to Settings → Connections.
    onSuccess: (r) => window.location.assign(r.authorization_url),
  });
}

export function useDisconnectGoogle() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<{ revoked_at_google: boolean }>("/integrations/google", { method: "DELETE" }),
    onSettled: () => qc.invalidateQueries(),
  });
}

export function useSyncGoogleCalendar() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<CalendarSyncResult>("/integrations/google/calendar/sync", { method: "POST" }),
    onSettled: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: integrationKeys.all }),
        qc.invalidateQueries({ queryKey: ["calendar"] }),
        qc.invalidateQueries({ queryKey: ["today"] }),
      ]),
  });
}

const AUTO_SYNC_EVERY_MS = 60_000;
const AUTO_SYNC_MAX_AGE_S = 45;

/**
 * Keeps Google Calendar changes flowing in while a calendar-showing page is open: checks on
 * mount, when the window regains focus, and every minute while visible. The server only calls
 * Google if its last sync (the worker syncs every minute too) is older than 45 seconds, and the
 * page refetches only when something changed.
 */
export function useAutoCalendarSync() {
  const { connected } = useGoogleFeature("calendar");
  const qc = useQueryClient();
  const lastSyncedAt = useRef<string | null>(null);

  useEffect(() => {
    if (!connected) return;
    let active = true;
    let running = false;
    const run = async () => {
      if (running || document.visibilityState !== "visible") return;
      running = true;
      try {
        const r = await api<CalendarSyncResult>(
          `/integrations/google/calendar/sync?max_age=${AUTO_SYNC_MAX_AGE_S}`,
          { method: "POST" },
        );
        if (!active) return;
        const changed =
          r.created + r.updated + r.removed > 0 ||
          (lastSyncedAt.current !== null && r.synced_at !== lastSyncedAt.current);
        lastSyncedAt.current = r.synced_at;
        if (changed)
          await Promise.all([
            qc.invalidateQueries({ queryKey: ["calendar"] }),
            qc.invalidateQueries({ queryKey: ["today"] }),
            qc.invalidateQueries({ queryKey: integrationKeys.all }),
          ]);
      } catch (err) {
        // Background refresh: failures show in Settings → Connections (last sync error).
        console.warn("Google Calendar auto-sync failed", err);
      } finally {
        running = false;
      }
    };
    void run();
    const timer = window.setInterval(run, AUTO_SYNC_EVERY_MS);
    window.addEventListener("focus", run);
    document.addEventListener("visibilitychange", run);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", run);
      document.removeEventListener("visibilitychange", run);
    };
  }, [connected, qc]);
}

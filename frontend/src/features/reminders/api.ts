"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { NotificationList, Reminder, ReminderCreate, ReminderUpdate } from "@/types";

export type ReminderView = "upcoming" | "attention" | "completed" | "all";

export const reminderKeys = {
  all: ["reminders"] as const,
  list: (view: ReminderView) => ["reminders", view] as const,
};

export function useReminders(view: ReminderView) {
  return useQuery({
    queryKey: reminderKeys.list(view),
    queryFn: () => api<Reminder[]>(`/reminders?view=${view}`),
  });
}

export function useInvalidateReminders() {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: reminderKeys.all }),
      qc.invalidateQueries({ queryKey: ["today"] }),
    ]);
}

function useReminderMutation<V, R>(fn: (v: V) => Promise<R>) {
  const invalidate = useInvalidateReminders();
  return useMutation({ mutationFn: fn, onSettled: invalidate });
}

export const useCreateReminder = () =>
  useReminderMutation((body: ReminderCreate) => api<Reminder>("/reminders", { method: "POST", body }));

export const useUpdateReminder = () =>
  useReminderMutation(({ id, body }: { id: string; body: ReminderUpdate }) =>
    api<Reminder>(`/reminders/${id}`, { method: "PATCH", body }),
  );

export const useSnoozeReminder = () =>
  useReminderMutation(({ id, ...body }: { id: string; minutes?: number; until?: string }) =>
    api<Reminder>(`/reminders/${id}/snooze`, { method: "POST", body }),
  );

export const useCompleteReminder = () =>
  useReminderMutation((id: string) => api<Reminder>(`/reminders/${id}/complete`, { method: "POST" }));

export const useDeleteReminder = () =>
  useReminderMutation((id: string) => api(`/reminders/${id}`, { method: "DELETE" }));

export const notificationKeys = { all: ["notifications"] as const };

export function useNotifications() {
  return useQuery({
    queryKey: notificationKeys.all,
    queryFn: () => api<NotificationList>("/notifications?limit=30"),
    refetchInterval: 60_000,
  });
}

export function useMarkNotificationRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }),
    onSettled: () => qc.invalidateQueries({ queryKey: notificationKeys.all }),
  });
}

export function useMarkAllNotificationsRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSettled: () => qc.invalidateQueries({ queryKey: notificationKeys.all }),
  });
}

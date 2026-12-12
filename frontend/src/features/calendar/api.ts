"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { CalendarEvent, EventCreate, EventSaveResult, EventUpdate, FreeSlots, Occurrence } from "@/types";

export const calendarKeys = {
  all: ["calendar"] as const,
  range: (start: string, end: string) => ["calendar", "range", start, end] as const,
  event: (id: string) => ["calendar", "event", id] as const,
  free: (day: string) => ["calendar", "free", day] as const,
};

export function useOccurrences(start: Date, end: Date) {
  const s = start.toISOString();
  const e = end.toISOString();
  return useQuery({
    queryKey: calendarKeys.range(s, e),
    queryFn: () =>
      api<Occurrence[]>(`/calendar/occurrences?start=${encodeURIComponent(s)}&end=${encodeURIComponent(e)}`),
    placeholderData: keepPreviousData,
  });
}

export function useEvent(id: string | null) {
  return useQuery({
    queryKey: calendarKeys.event(id ?? ""),
    queryFn: () => api<CalendarEvent>(`/calendar/events/${id}`),
    enabled: !!id,
  });
}

export function useFreeSlots(day: string, enabled = true) {
  return useQuery({
    queryKey: calendarKeys.free(day),
    queryFn: () => api<FreeSlots>(`/calendar/free-slots?date=${day}&min_minutes=30`),
    enabled,
  });
}

export function checkConflicts(body: { start_at: string; end_at: string; exclude_event_id?: string | null }) {
  return api<Occurrence[]>("/calendar/conflicts", { method: "POST", body });
}

function useCalendarMutation<V, R>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSettled: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: calendarKeys.all }),
        qc.invalidateQueries({ queryKey: ["reminders"] }),
        qc.invalidateQueries({ queryKey: ["today"] }),
      ]),
  });
}

export const useCreateEvent = () =>
  useCalendarMutation((body: EventCreate) => api<EventSaveResult>("/calendar/events", { method: "POST", body }));

export const useUpdateEvent = () =>
  useCalendarMutation(({ id, body }: { id: string; body: EventUpdate }) =>
    api<EventSaveResult>(`/calendar/events/${id}`, { method: "PATCH", body }),
  );

export const useDeleteEvent = () =>
  useCalendarMutation((id: string) => api(`/calendar/events/${id}`, { method: "DELETE" }));

export const useExcludeOccurrence = () =>
  useCalendarMutation(({ id, start }: { id: string; start: string }) =>
    api<CalendarEvent>(`/calendar/events/${id}/exclude`, { method: "POST", body: { occurrence_start: start } }),
  );

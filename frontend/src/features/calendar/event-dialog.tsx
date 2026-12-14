"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { DatePicker } from "@/components/common/date-picker";
import { Field, FormError } from "@/components/common/field";
import { RecurrenceSelect } from "@/components/common/recurrence-select";
import { useCurrentUser } from "@/components/shell/user-context";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useDebounced } from "@/hooks/use-debounced";
import { ApiError } from "@/lib/api";
import { addDays, dateToZoned, diffDays, formatInstant, todayIn, weekdayIndex, zonedToDate } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { useGoogleFeature } from "@/features/integrations/api";
import type { CalendarEvent, EventCreate } from "@/types";
import { checkConflicts, useCreateEvent, useDeleteEvent, useEvent, useExcludeOccurrence, useUpdateEvent } from "./api";
import { EVENT_COLORS, EVENT_SWATCH, type EventColor } from "./colors";

export type EventDialogState =
  | { mode: "create"; day: string; time?: string; allDay?: boolean }
  | { mode: "edit"; eventId: string; occurrenceStart?: string }
  | null;

const REMIND_OPTIONS: { value: string; label: string }[] = [
  { value: "none", label: "No reminder" },
  { value: "0", label: "At start time" },
  { value: "5", label: "5 minutes before" },
  { value: "10", label: "10 minutes before" },
  { value: "15", label: "15 minutes before" },
  { value: "30", label: "30 minutes before" },
  { value: "60", label: "1 hour before" },
  { value: "1440", label: "1 day before" },
];

export function EventDialog({ state, onClose }: { state: EventDialogState; onClose: () => void }) {
  return (
    <Dialog open={state !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        {state?.mode === "create" && <EventForm key="new" event={null} create={state} onClose={onClose} />}
        {state?.mode === "edit" && (
          <EditLoader eventId={state.eventId} occurrenceStart={state.occurrenceStart} onClose={onClose} />
        )}
      </DialogContent>
    </Dialog>
  );
}

function EditLoader({ eventId, occurrenceStart, onClose }: { eventId: string; occurrenceStart?: string; onClose: () => void }) {
  const event = useEvent(eventId);
  if (event.isPending)
    return (
      <div className="grid gap-4">
        <DialogTitle className="sr-only">Loading event</DialogTitle>
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-9" />
        <Skeleton className="h-9" />
      </div>
    );
  if (event.isError)
    return (
      <div className="grid gap-3">
        <DialogTitle>Event unavailable</DialogTitle>
        <p className="text-muted-foreground text-sm">{errorMessage(event.error)}</p>
      </div>
    );
  return <EventForm key={event.data.id} event={event.data} occurrenceStart={occurrenceStart} onClose={onClose} />;
}

type Draft = {
  title: string;
  allDay: boolean;
  startDay: string;
  startTime: string;
  endDay: string;
  endTime: string;
  rule: string | null;
  location: string;
  description: string;
  remind: string;
  color: EventColor;
};

function initialDraft(event: CalendarEvent | null, create: { day: string; time?: string; allDay?: boolean } | undefined, tz: string, defaultRemind: string): Draft {
  if (event) {
    const s = dateToZoned(event.start_at, tz);
    const e = dateToZoned(event.end_at, tz);
    return {
      title: event.title,
      allDay: event.all_day,
      startDay: s.day,
      startTime: s.time,
      // All-day end is exclusive midnight; show the inclusive last day.
      endDay: event.all_day ? addDays(e.day, -1) : e.day,
      endTime: e.time,
      rule: event.recurrence_rule,
      location: event.location ?? "",
      description: event.description ?? "",
      remind: event.remind_minutes_before === null ? "none" : String(event.remind_minutes_before),
      color: (event.color as EventColor) ?? "default",
    };
  }
  const startTime = create?.time ?? "09:00";
  const [h, m] = startTime.split(":").map(Number);
  const endMins = Math.min(h * 60 + m + 60, 23 * 60 + 59);
  const endTime = `${String(Math.floor(endMins / 60)).padStart(2, "0")}:${String(endMins % 60).padStart(2, "0")}`;
  return {
    title: "",
    allDay: !!create?.allDay,
    startDay: create?.day ?? todayIn(tz),
    startTime,
    endDay: create?.day ?? todayIn(tz),
    endTime,
    rule: null,
    location: "",
    description: "",
    remind: defaultRemind,
    color: "default",
  };
}

function toInstants(d: Draft, tz: string) {
  if (d.allDay) {
    return { start: zonedToDate(d.startDay, "00:00", tz), end: zonedToDate(addDays(d.endDay, 1), "00:00", tz) };
  }
  return { start: zonedToDate(d.startDay, d.startTime, tz), end: zonedToDate(d.endDay, d.endTime, tz) };
}

function EventForm({
  event,
  create,
  occurrenceStart,
  onClose,
}: {
  event: CalendarEvent | null;
  create?: { day: string; time?: string; allDay?: boolean };
  occurrenceStart?: string;
  onClose: () => void;
}) {
  const user = useCurrentUser();
  const tz = user.profile.timezone;
  const fmt = user.preferences.time_format;
  const today = todayIn(tz);
  const [d, setD] = useState<Draft>(() => initialDraft(event, create, tz, "10"));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const createM = useCreateEvent();
  const updateM = useUpdateEvent();
  const deleteM = useDeleteEvent();
  const excludeM = useExcludeOccurrence();
  // Google events are editable (changes go to Google first); other sources stay read-only.
  const readOnly = event !== null && event.source !== "local" && event.source !== "google";
  const isGoogle = event?.source === "google";
  const googleCal = useGoogleFeature("calendar");
  const [calendar, setCalendar] = useState<"local" | "google">("local");

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((p) => ({ ...p, [k]: v }));
  const setStartDay = (day: string | null) => {
    if (!day) return;
    // Move the end with the start, keeping the length.
    setD((p) => {
      const span = diffDays(p.endDay, p.startDay);
      return { ...p, startDay: day, endDay: addDays(day, Math.max(span, 0)) };
    });
  };

  const { start, end } = toInstants(d, tz);
  const valid = end.getTime() > start.getTime();
  const debounced = useDebounced(valid && !d.allDay ? `${start.toISOString()}|${end.toISOString()}` : "", 300);
  const conflicts = useQuery({
    queryKey: ["calendar", "conflicts", debounced, event?.id],
    queryFn: () => {
      const [s, e] = debounced.split("|");
      return checkConflicts({ start_at: s, end_at: e, exclude_event_id: event?.id });
    },
    enabled: !!debounced,
  });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErrors({});
    setFormError(null);
    if (!d.title.trim()) return setErrors({ title: "Give the event a name" });
    if (!valid) return setErrors({ end_at: "End must be after start" });
    const body = {
      title: d.title.trim(),
      start_at: start.toISOString(),
      end_at: end.toISOString(),
      all_day: d.allDay,
      recurrence_rule: d.rule,
      location: d.location.trim() || null,
      description: d.description.trim() || null,
      remind_minutes_before: d.remind === "none" ? null : Number(d.remind),
      color: d.color,
    };
    try {
      const res = event
        ? await updateM.mutateAsync({ id: event.id, body })
        : await createM.mutateAsync({ ...body, calendar } satisfies EventCreate);
      const clash = res.conflicts.length;
      if (clash) toast.warning(`Saved. Overlaps with ${res.conflicts[0].title}${clash > 1 ? ` and ${clash - 1} more` : ""}.`);
      else toast.success(event ? "Event updated" : "Event added");
      onClose();
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length) setErrors(err.fieldErrors);
      setFormError(errorMessage(err));
    }
  }

  async function deleteSeries() {
    if (!event) return;
    try {
      await deleteM.mutateAsync(event.id);
      toast.success(event.recurrence_rule ? "Series deleted" : "Event deleted");
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  async function deleteOccurrence() {
    if (!event || !occurrenceStart) return;
    try {
      await excludeM.mutateAsync({ id: event.id, start: occurrenceStart });
      toast.success("Removed this occurrence");
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-5">
      <DialogHeader>
        <DialogTitle>{event ? "Edit event" : "New event"}</DialogTitle>
        <DialogDescription>
          {event?.recurrence_rule ? "Changes apply to every occurrence." : `Times in ${tz}.`}
        </DialogDescription>
      </DialogHeader>
      {isGoogle && (
        <p className="bg-muted/40 text-muted-foreground -mt-2 rounded-lg border px-3 py-2 text-xs">
          From your Google Calendar. Changes to the details and time are saved to Google; colour and reminders stay in
          AutoLife.
        </p>
      )}
      {!event && googleCal.connected && (
        <Field id="ev-calendar" label="Calendar">
          <Select value={calendar} onValueChange={(v) => setCalendar(v as "local" | "google")}>
            <SelectTrigger id="ev-calendar" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="local">AutoLife only</SelectItem>
              <SelectItem value="google">Google Calendar ({googleCal.account?.email})</SelectItem>
            </SelectContent>
          </Select>
        </Field>
      )}
      <FormError message={formError} />
      <Field id="ev-title" label="Title" error={errors.title}>
        <Input
          id="ev-title"
          autoFocus={!event}
          value={d.title}
          maxLength={300}
          disabled={readOnly}
          placeholder="Meeting with Rahul"
          onChange={(e) => set("title", e.target.value)}
          aria-invalid={!!errors.title}
        />
      </Field>
      <div className="flex items-center gap-2">
        <Switch id="ev-allday" checked={d.allDay} onCheckedChange={(v) => set("allDay", v)} disabled={readOnly} />
        <Label htmlFor="ev-allday">All day</Label>
      </div>
      <div className="grid gap-3">
        <div className="grid grid-cols-[1fr_auto] items-end gap-2">
          <Field id="ev-start" label="Starts">
            <DatePicker id="ev-start" value={d.startDay} onChange={setStartDay} today={today} allowClear={false} weekStartsOn={user.preferences.week_starts_on} disabled={readOnly} />
          </Field>
          {!d.allDay && (
            <Input aria-label="Start time" type="time" value={d.startTime} className="w-32" disabled={readOnly} onChange={(e) => set("startTime", e.target.value)} />
          )}
        </div>
        <div className="grid grid-cols-[1fr_auto] items-end gap-2">
          <Field id="ev-end" label="Ends" error={errors.end_at}>
            <DatePicker id="ev-end" value={d.endDay} onChange={(v) => v && set("endDay", v)} today={today} allowClear={false} weekStartsOn={user.preferences.week_starts_on} disabled={readOnly} aria-invalid={!!errors.end_at} />
          </Field>
          {!d.allDay && (
            <Input aria-label="End time" type="time" value={d.endTime} className="w-32" disabled={readOnly} onChange={(e) => set("endTime", e.target.value)} />
          )}
        </div>
        {!valid && <p className="text-destructive text-xs">End must be after start.</p>}
        {valid && !!conflicts.data?.length && (
          <div role="status" className="flex gap-2 rounded-lg border border-amber-500/30 bg-amber-500/8 px-3 py-2 text-xs text-amber-800 dark:text-amber-300">
            <AlertTriangle className="mt-px size-3.5 shrink-0" />
            <span>
              Overlaps with{" "}
              {conflicts.data
                .slice(0, 2)
                .map((c) => `${c.title} (${formatInstant(c.start, tz, fmt)}–${formatInstant(c.end, tz, fmt)})`)
                .join(", ")}
              {conflicts.data.length > 2 && ` and ${conflicts.data.length - 2} more`}. You can still save it.
            </span>
          </div>
        )}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field id="ev-repeat" label="Repeat" error={errors.recurrence_rule}>
          <RecurrenceSelect id="ev-repeat" value={d.rule} onChange={(v) => set("rule", v)} weekday={weekdayIndex(d.startDay)} disabled={readOnly} />
        </Field>
        <Field id="ev-remind" label="Reminder">
          <Select value={d.remind} onValueChange={(v) => set("remind", v)} disabled={readOnly}>
            <SelectTrigger id="ev-remind" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {REMIND_OPTIONS.map((o) => (
                <SelectItem key={o.value} value={o.value}>
                  {o.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
      </div>
      <Field id="ev-location" label="Location">
        <Input id="ev-location" value={d.location} maxLength={300} disabled={readOnly} onChange={(e) => set("location", e.target.value)} placeholder="Add a place or link" />
      </Field>
      <Field id="ev-notes" label="Notes">
        <Textarea id="ev-notes" rows={2} value={d.description} disabled={readOnly} onChange={(e) => set("description", e.target.value)} />
      </Field>
      <fieldset className="grid gap-2">
        <legend className="mb-2 text-sm font-medium">Colour</legend>
        <div className="flex gap-2">
          {EVENT_COLORS.map((c) => (
            <button
              key={c}
              type="button"
              aria-label={c}
              aria-pressed={d.color === c}
              disabled={readOnly}
              onClick={() => set("color", c)}
              className={cn(
                "size-6 rounded-full ring-offset-2 ring-offset-background transition-shadow outline-none focus-visible:ring-2 focus-visible:ring-ring",
                EVENT_SWATCH[c],
                d.color === c && "ring-foreground/70 ring-2",
              )}
            />
          ))}
        </div>
      </fieldset>
      <DialogFooter className="items-center sm:justify-between">
        {event ? (
          <Button type="button" variant="ghost" onClick={() => setConfirmDelete(true)}>
            <Trash2 /> Delete
          </Button>
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          {!readOnly && (
            <Button type="submit" disabled={createM.isPending || updateM.isPending}>
              {event ? "Save" : "Add event"}
            </Button>
          )}
        </div>
      </DialogFooter>
      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{event?.recurrence_rule ? "Delete repeating event?" : "Delete this event?"}</AlertDialogTitle>
            <AlertDialogDescription>
              {event?.recurrence_rule
                ? "Remove just this occurrence, or every occurrence in the series."
                : `“${event?.title}” and its reminder will be removed.`}
              {isGoogle && " It will also be removed from your Google Calendar."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            {event?.recurrence_rule && occurrenceStart && (
              <AlertDialogAction variant="outline" onClick={deleteOccurrence}>
                This occurrence
              </AlertDialogAction>
            )}
            <AlertDialogAction variant="destructive" onClick={deleteSeries}>
              {event?.recurrence_rule ? "All occurrences" : "Delete"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </form>
  );
}

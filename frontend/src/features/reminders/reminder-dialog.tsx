"use client";

import { Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { DatePicker } from "@/components/common/date-picker";
import { Field, FormError } from "@/components/common/field";
import { RecurrenceSelect } from "@/components/common/recurrence-select";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import { dateToZoned, todayIn, weekdayIndex, zonedToDate } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { utcOffsetLabel } from "@/lib/time";
import type { Reminder } from "@/types";
import { useCreateReminder, useDeleteReminder, useUpdateReminder } from "./api";

export type ReminderDefaults = { title?: string; notes?: string; day?: string; time?: string };
export type ReminderDialogState =
  | { mode: "create"; defaults?: ReminderDefaults }
  | { mode: "edit"; reminder: Reminder }
  | null;

export function ReminderDialog({ state, onClose }: { state: ReminderDialogState; onClose: () => void }) {
  return (
    <Dialog open={state !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        {state && (
          <Body
            key={state.mode === "edit" ? state.reminder.id : "new"}
            reminder={state.mode === "edit" ? state.reminder : null}
            defaults={state.mode === "create" ? state.defaults : undefined}
            onClose={onClose}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

function defaultTime(tz: string): { day: string; time: string } {
  // Next round hour, at least 30 minutes away.
  const at = new Date(Date.now() + 30 * 60_000);
  at.setMinutes(0, 0, 0);
  at.setHours(at.getHours() + 1);
  return dateToZoned(at, tz);
}

function Body({
  reminder,
  defaults,
  onClose,
}: {
  reminder: Reminder | null;
  defaults?: ReminderDefaults;
  onClose: () => void;
}) {
  const user = useCurrentUser();
  const tz = user.profile.timezone;
  const fallback = defaultTime(tz);
  const initial = reminder
    ? dateToZoned(reminder.remind_at, reminder.timezone)
    : { day: defaults?.day ?? fallback.day, time: defaults?.time ?? fallback.time };
  const [title, setTitle] = useState(reminder?.title ?? defaults?.title ?? "");
  const [notes, setNotes] = useState(reminder?.notes ?? defaults?.notes ?? "");
  const [day, setDay] = useState<string | null>(initial.day);
  const [time, setTime] = useState(initial.time);
  const [rule, setRule] = useState<string | null>(reminder?.recurrence_rule ?? null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const create = useCreateReminder();
  const update = useUpdateReminder();
  const remove = useDeleteReminder();
  const managed = !!reminder?.event_id;
  const zone = reminder?.timezone ?? tz;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErrors({});
    setFormError(null);
    if (!title.trim()) return setErrors({ title: "What should we remind you about?" });
    if (!day || !time) return setErrors({ remind_at: "Pick a date and time" });
    const remindAt = zonedToDate(day, time, zone);
    const scheduleChanged =
      !reminder ||
      remindAt.getTime() !== new Date(reminder.remind_at).getTime() ||
      rule !== (reminder.recurrence_rule ?? null) ||
      reminder.status === "completed" ||
      reminder.status === "cancelled";
    if (scheduleChanged && !rule && remindAt.getTime() < Date.now() - 60_000)
      return setErrors({ remind_at: "That time has already passed" });
    try {
      if (reminder) {
        await update.mutateAsync({
          id: reminder.id,
          body: managed
            ? { notes: notes.trim() || null }
            : {
                title: title.trim(),
                notes: notes.trim() || null,
                ...(scheduleChanged ? { remind_at: remindAt.toISOString(), recurrence_rule: rule } : {}),
              },
        });
        toast.success("Reminder updated");
      } else {
        await create.mutateAsync({
          title: title.trim(),
          notes: notes.trim() || null,
          remind_at: remindAt.toISOString(),
          recurrence_rule: rule,
        });
        toast.success("Reminder set");
      }
      onClose();
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length) setErrors(err.fieldErrors);
      setFormError(errorMessage(err));
    }
  }

  async function doDelete() {
    if (!reminder) return;
    try {
      await remove.mutateAsync(reminder.id);
      toast.success("Reminder deleted");
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-5">
      <DialogHeader>
        <DialogTitle>{reminder ? "Edit reminder" : "New reminder"}</DialogTitle>
        <DialogDescription>
          {managed
            ? "This reminder follows its calendar event. Change the time from the event."
            : `Times are in ${zone} (${utcOffsetLabel(zone)}).`}
        </DialogDescription>
      </DialogHeader>
      <FormError message={formError} />
      <Field id="rem-title" label="Remind me to" error={errors.title}>
        <Input
          id="rem-title"
          autoFocus={!reminder}
          disabled={managed}
          value={title}
          maxLength={300}
          placeholder="Call Mom"
          onChange={(e) => setTitle(e.target.value)}
          aria-invalid={!!errors.title}
        />
      </Field>
      <div className="grid grid-cols-[1fr_auto] gap-3">
        <Field id="rem-day" label="Date" error={errors.remind_at}>
          <DatePicker
            id="rem-day"
            value={day}
            onChange={setDay}
            allowClear={false}
            disabled={managed}
            today={todayIn(zone)}
            weekStartsOn={user.preferences.week_starts_on}
            aria-invalid={!!errors.remind_at}
          />
        </Field>
        <Field id="rem-time" label="Time">
          <Input
            id="rem-time"
            type="time"
            required
            disabled={managed}
            value={time}
            onChange={(e) => setTime(e.target.value)}
            className="w-32"
          />
        </Field>
      </div>
      <Field id="rem-repeat" label="Repeat" error={errors.recurrence_rule}>
        <RecurrenceSelect
          id="rem-repeat"
          value={rule}
          onChange={setRule}
          weekday={weekdayIndex(day ?? todayIn(zone))}
          disabled={managed}
        />
      </Field>
      <Field id="rem-notes" label="Notes" error={errors.notes}>
        <Textarea id="rem-notes" rows={2} value={notes} maxLength={5000} onChange={(e) => setNotes(e.target.value)} />
      </Field>
      <DialogFooter className="items-center sm:justify-between">
        {reminder ? (
          <Button type="button" variant="ghost" onClick={doDelete} disabled={remove.isPending}>
            <Trash2 /> Delete
          </Button>
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={create.isPending || update.isPending}>
            {reminder ? "Save" : "Set reminder"}
          </Button>
        </div>
      </DialogFooter>
    </form>
  );
}

"use client";

import { Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { ChoiceChip } from "@/components/common/choice-chip";
import { Field } from "@/components/common/field";
import { TimezoneSelect } from "@/components/common/timezone-select";
import { SettingsCard } from "@/components/settings/section";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useUpdateProfile } from "@/hooks/use-user";
import { ApiError } from "@/lib/api";
import { FOCUS_AREAS, LIFESTYLES } from "@/lib/profile-options";
import { canonicalTimezone } from "@/lib/time";
import type { FocusArea, Lifestyle, User } from "@/types";

function initialState(user: User) {
  return {
    display_name: user.profile.display_name,
    lifestyle: (user.profile.lifestyle ?? "") as Lifestyle | "",
    timezone: canonicalTimezone(user.profile.timezone),
    work_start: user.profile.work_start?.slice(0, 5) ?? "",
    work_end: user.profile.work_end?.slice(0, 5) ?? "",
    focus_areas: user.profile.focus_areas as FocusArea[],
  };
}

export function ProfileSection() {
  const user = useCurrentUser();
  const update = useUpdateProfile();
  const [form, setForm] = useState(() => initialState(user));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const initial = initialState(user);
  const dirty = JSON.stringify(form) !== JSON.stringify(initial);
  const hoursInvalid = !!form.work_start && !!form.work_end && form.work_start >= form.work_end;
  const hoursPartial = !!form.work_start !== !!form.work_end;

  async function save() {
    setErrors({});
    try {
      const saved = await update.mutateAsync({
        display_name: form.display_name.trim(),
        lifestyle: form.lifestyle || null,
        timezone: form.timezone,
        work_start: form.work_start || null,
        work_end: form.work_end || null,
        focus_areas: form.focus_areas,
      });
      setForm(initialState(saved));
      toast.success("Profile saved");
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      toast.error(err instanceof ApiError ? err.message : "Couldn't save your profile");
    }
  }

  return (
    <div className="grid gap-6">
      <SettingsCard
        title="Profile"
        description="How Autolife addresses you and plans your time."
        footer={
          <>
            <Button variant="ghost" disabled={!dirty || update.isPending} onClick={() => setForm(initial)}>
              Discard
            </Button>
            <Button
              disabled={!dirty || update.isPending || hoursInvalid || hoursPartial || !form.display_name.trim()}
              onClick={save}
            >
              {update.isPending && <Loader2 className="animate-spin" />}
              Save changes
            </Button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="pf-name" label="Name" error={errors.display_name}>
            <Input
              id="pf-name"
              value={form.display_name}
              maxLength={80}
              onChange={(e) => setForm({ ...form, display_name: e.target.value })}
            />
          </Field>
          <Field id="pf-email" label="Email" hint="Email changes aren't supported yet.">
            <Input id="pf-email" value={user.email} disabled readOnly />
          </Field>
        </div>
        <Field id="pf-life" label="What best describes you?">
          <Select
            value={form.lifestyle || "none"}
            onValueChange={(v) => setForm({ ...form, lifestyle: v === "none" ? "" : (v as Lifestyle) })}
          >
            <SelectTrigger id="pf-life" className="w-full sm:w-72">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">Prefer not to say</SelectItem>
              {LIFESTYLES.map((l) => (
                <SelectItem key={l.value} value={l.value}>
                  {l.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field id="pf-tz" label="Timezone" error={errors.timezone}>
          <TimezoneSelect id="pf-tz" value={form.timezone} onChange={(tz) => setForm({ ...form, timezone: tz })} />
        </Field>
        <div className="grid grid-cols-2 gap-4">
          <Field id="pf-start" label="Working day starts">
            <Input id="pf-start" type="time" value={form.work_start} onChange={(e) => setForm({ ...form, work_start: e.target.value })} />
          </Field>
          <Field
            id="pf-end"
            label="Working day ends"
            error={hoursInvalid ? "Must be after the start" : hoursPartial ? "Set both times, or neither" : errors.work_end}
          >
            <Input
              id="pf-end"
              type="time"
              value={form.work_end}
              aria-invalid={hoursInvalid || hoursPartial}
              onChange={(e) => setForm({ ...form, work_end: e.target.value })}
            />
          </Field>
        </div>
        <div className="grid gap-2">
          <span className="text-sm font-medium">Focus areas</span>
          <div className="flex flex-wrap gap-2">
            {FOCUS_AREAS.map((f) => {
              const selected = form.focus_areas.includes(f.value);
              return (
                <ChoiceChip
                  key={f.value}
                  selected={selected}
                  onClick={() =>
                    setForm({
                      ...form,
                      focus_areas: selected ? form.focus_areas.filter((x) => x !== f.value) : [...form.focus_areas, f.value],
                    })
                  }
                >
                  {f.label}
                </ChoiceChip>
              );
            })}
          </div>
        </div>
      </SettingsCard>
    </div>
  );
}

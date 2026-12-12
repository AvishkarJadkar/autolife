"use client";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { describeRule, presetLabel, presetRule, ruleToPreset, type RepeatPreset } from "@/lib/recurrence";

const PRESETS: RepeatPreset[] = ["none", "daily", "weekdays", "weekly", "monthly", "yearly"];

/** Repeat picker. `weekday` (0 = Mon) drives the "Every <weekday>" option. */
export function RecurrenceSelect({
  id,
  value,
  onChange,
  weekday,
  disabled,
}: {
  id?: string;
  value: string | null;
  onChange: (rule: string | null) => void;
  weekday: number;
  disabled?: boolean;
}) {
  const current = ruleToPreset(value);
  return (
    <Select
      value={current}
      disabled={disabled}
      onValueChange={(v) => {
        if (v !== "custom") onChange(presetRule(v as RepeatPreset, weekday));
      }}
    >
      <SelectTrigger id={id} className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {PRESETS.map((p) => (
          <SelectItem key={p} value={p}>
            {presetLabel(p, weekday)}
          </SelectItem>
        ))}
        {current === "custom" && <SelectItem value="custom">{describeRule(value)}</SelectItem>}
      </SelectContent>
    </Select>
  );
}

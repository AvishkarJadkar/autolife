/** Friendly recurrence presets mapped to the RRULE bodies the backend accepts. */

export const WEEKDAY_CODES = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"] as const;
const WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export type RepeatPreset = "none" | "daily" | "weekdays" | "weekly" | "monthly" | "yearly" | "custom";

export function presetRule(preset: RepeatPreset, weekday: number): string | null {
  switch (preset) {
    case "daily":
      return "FREQ=DAILY";
    case "weekdays":
      return "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR";
    case "weekly":
      return `FREQ=WEEKLY;BYDAY=${WEEKDAY_CODES[weekday]}`;
    case "monthly":
      return "FREQ=MONTHLY";
    case "yearly":
      return "FREQ=YEARLY";
    default:
      return null;
  }
}

export function ruleToPreset(rule: string | null | undefined): RepeatPreset {
  if (!rule) return "none";
  const r = rule.toUpperCase();
  if (r === "FREQ=DAILY") return "daily";
  if (r === "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR") return "weekdays";
  if (/^FREQ=WEEKLY;BYDAY=(MO|TU|WE|TH|FR|SA|SU)$/.test(r)) return "weekly";
  if (r === "FREQ=MONTHLY") return "monthly";
  if (r === "FREQ=YEARLY") return "yearly";
  return "custom";
}

export function presetLabel(preset: RepeatPreset, weekday: number): string {
  switch (preset) {
    case "none":
      return "Doesn't repeat";
    case "daily":
      return "Every day";
    case "weekdays":
      return "Every weekday";
    case "weekly":
      return `Every ${WEEKDAY_NAMES[weekday]}`;
    case "monthly":
      return "Every month";
    case "yearly":
      return "Every year";
    case "custom":
      return "Custom";
  }
}

/** Short human description of any RRULE we might receive (including AI-created ones later). */
export function describeRule(rule: string | null | undefined): string | null {
  if (!rule) return null;
  const parts = Object.fromEntries(
    rule.toUpperCase().split(";").map((p) => p.split("=") as [string, string]),
  );
  const interval = Number(parts.INTERVAL ?? 1);
  const unit: Record<string, string> = { DAILY: "day", WEEKLY: "week", MONTHLY: "month", YEARLY: "year" };
  const u = unit[parts.FREQ] ?? "time";
  let text = interval > 1 ? `Every ${interval} ${u}s` : `Every ${u}`;
  if (parts.BYDAY) {
    const days = parts.BYDAY.split(",");
    if (days.join(",") === "MO,TU,WE,TH,FR") text = interval > 1 ? `${text} on weekdays` : "Every weekday";
    else {
      const names = days.map((d: string) => WEEKDAY_NAMES[WEEKDAY_CODES.indexOf(d as never)]?.slice(0, 3) ?? d);
      text = interval > 1 ? `${text} on ${names.join(", ")}` : `Every ${names.join(", ")}`;
    }
  }
  if (parts.COUNT) text += `, ${parts.COUNT} times`;
  return text;
}

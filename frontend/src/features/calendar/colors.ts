export const EVENT_COLORS = ["default", "blue", "green", "amber", "rose", "violet"] as const;
export type EventColor = (typeof EVENT_COLORS)[number];

/** Soft fills with a strong left edge: readable in both themes, never loud. */
export const EVENT_STYLE: Record<string, string> = {
  default: "bg-foreground/[0.06] border-foreground/50 text-foreground",
  blue: "bg-sky-500/12 border-sky-500 text-sky-950 dark:text-sky-100",
  green: "bg-emerald-500/12 border-emerald-500 text-emerald-950 dark:text-emerald-100",
  amber: "bg-amber-500/14 border-amber-500 text-amber-950 dark:text-amber-100",
  rose: "bg-rose-500/12 border-rose-500 text-rose-950 dark:text-rose-100",
  violet: "bg-violet-500/12 border-violet-500 text-violet-950 dark:text-violet-100",
};

export const EVENT_SWATCH: Record<string, string> = {
  default: "bg-foreground/60",
  blue: "bg-sky-500",
  green: "bg-emerald-500",
  amber: "bg-amber-500",
  rose: "bg-rose-500",
  violet: "bg-violet-500",
};

export const EVENT_COLORS = ["default", "blue", "green", "amber", "rose", "violet"] as const;
export type EventColor = (typeof EVENT_COLORS)[number];

/**
 * Event colours come from the chart palette so the calendar shares the app's hues.
 * Soft fills with a strong left edge; text stays ink so it reads in both themes.
 * The stored names (blue, green, ...) are kept for existing data.
 */
export const EVENT_STYLE: Record<string, string> = {
  default: "bg-foreground/[0.06] border-foreground/50 text-foreground",
  blue: "bg-chart-1/14 border-chart-1 text-foreground",
  green: "bg-chart-2/14 border-chart-2 text-foreground",
  amber: "bg-chart-3/16 border-chart-3 text-foreground",
  rose: "bg-chart-4/14 border-chart-4 text-foreground",
  violet: "bg-chart-5/14 border-chart-5 text-foreground",
};

export const EVENT_SWATCH: Record<string, string> = {
  default: "bg-foreground/60",
  blue: "bg-chart-1",
  green: "bg-chart-2",
  amber: "bg-chart-3",
  rose: "bg-chart-4",
  violet: "bg-chart-5",
};

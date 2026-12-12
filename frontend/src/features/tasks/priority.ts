import type { Priority } from "@/types";

export const PRIORITIES: { value: Priority; label: string }[] = [
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

/** Ring colour of the completion circle. Restrained: only urgent work gets colour. */
export const PRIORITY_RING: Record<Priority, string> = {
  critical: "border-red-500 dark:border-red-400",
  high: "border-amber-500 dark:border-amber-400",
  medium: "border-sky-500/70 dark:border-sky-400/70",
  low: "border-muted-foreground/40",
};

export const PRIORITY_DOT: Record<Priority, string> = {
  critical: "bg-red-500",
  high: "bg-amber-500",
  medium: "bg-sky-500",
  low: "bg-muted-foreground/40",
};

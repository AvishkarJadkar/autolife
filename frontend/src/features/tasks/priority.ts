import type { Priority } from "@/types";

export const PRIORITIES: { value: Priority; label: string }[] = [
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

/** Ring colour of the completion circle. Restrained: only urgent work gets colour. */
export const PRIORITY_RING: Record<Priority, string> = {
  critical: "border-destructive",
  high: "border-warning",
  medium: "border-brand/70",
  low: "border-muted-foreground/40",
};

export const PRIORITY_DOT: Record<Priority, string> = {
  critical: "bg-destructive",
  high: "bg-warning",
  medium: "bg-brand",
  low: "bg-muted-foreground/40",
};

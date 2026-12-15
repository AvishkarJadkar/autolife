import { Annoyed, Frown, Laugh, Meh, Smile, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export const MOODS: { value: number; label: string; icon: LucideIcon }[] = [
  { value: 1, label: "Rough", icon: Frown },
  { value: 2, label: "Low", icon: Annoyed },
  { value: 3, label: "Okay", icon: Meh },
  { value: 4, label: "Good", icon: Smile },
  { value: 5, label: "Great", icon: Laugh },
];

export function MoodIcon({ mood, className }: { mood: number | null | undefined; className?: string }) {
  const m = MOODS.find((x) => x.value === mood);
  if (!m) return null;
  const Icon = m.icon;
  return <Icon aria-label={`Mood: ${m.label}`} className={cn("size-3.5", className)} />;
}

export function MoodPicker({ value, onChange }: { value: number | null; onChange: (v: number | null) => void }) {
  return (
    <div role="radiogroup" aria-label="Mood" className="flex gap-1">
      {MOODS.map((m) => {
        const Icon = m.icon;
        const active = value === m.value;
        return (
          <button
            key={m.value}
            type="button"
            role="radio"
            aria-checked={active}
            title={m.label}
            onClick={() => onChange(active ? null : m.value)}
            className={cn(
              "flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
              active ? "bg-primary text-primary-foreground border-transparent" : "text-muted-foreground hover:text-foreground",
            )}
          >
            <Icon className="size-3.5" />
            <span className="hidden sm:inline">{m.label}</span>
          </button>
        );
      })}
    </div>
  );
}

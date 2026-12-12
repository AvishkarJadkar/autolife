"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { cn } from "@/lib/utils";
import type { Theme } from "@/types";

const OPTIONS: { value: Theme; label: string; icon: typeof Sun }[] = [
  { value: "system", label: "System", icon: Monitor },
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
];

/** Applies the theme immediately and reports the choice so the caller can persist it. */
export function ThemePicker({ value, onChange }: { value: Theme; onChange: (t: Theme) => void }) {
  const { setTheme } = useTheme();
  return (
    <div role="radiogroup" aria-label="Theme" className="grid grid-cols-3 gap-2">
      {OPTIONS.map(({ value: v, label, icon: Icon }) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={value === v}
          onClick={() => {
            setTheme(v);
            onChange(v);
          }}
          className={cn(
            "flex flex-col items-center gap-1.5 rounded-xl border px-3 py-3 text-sm transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
            value === v ? "border-foreground bg-muted/60" : "hover:bg-muted/50",
          )}
        >
          <Icon className="size-4" />
          {label}
        </button>
      ))}
    </div>
  );
}

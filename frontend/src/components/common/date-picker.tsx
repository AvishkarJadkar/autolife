"use client";

import { CalendarDays, X } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { addDays, relativeDay, startOfWeek } from "@/lib/dates";
import { cn } from "@/lib/utils";

const toISO = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const fromISO = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
};

/** Calendar-date picker with quick choices. Value is YYYY-MM-DD or null. */
export function DatePicker({
  id,
  value,
  onChange,
  today,
  weekStartsOn = 0,
  placeholder = "No date",
  allowClear = true,
  className,
  disabled,
  "aria-invalid": invalid,
}: {
  disabled?: boolean;
  id?: string;
  value: string | null;
  onChange: (v: string | null) => void;
  today: string;
  weekStartsOn?: number;
  placeholder?: string;
  allowClear?: boolean;
  className?: string;
  "aria-invalid"?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const pick = (v: string | null) => {
    onChange(v);
    setOpen(false);
  };
  const nextWeek = addDays(startOfWeek(today, weekStartsOn), 7);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <div className={cn("relative", className)}>
        <PopoverTrigger asChild>
          <Button
            id={id}
            type="button"
            variant="outline"
            aria-invalid={invalid}
            disabled={disabled}
            className={cn("w-full justify-start font-normal", !value && "text-muted-foreground", allowClear && value && "pr-8")}
          >
            <CalendarDays className="text-muted-foreground" />
            {value ? relativeDay(value, today) : placeholder}
          </Button>
        </PopoverTrigger>
        {allowClear && value && !disabled && (
          <button
            type="button"
            aria-label="Clear date"
            onClick={() => onChange(null)}
            className="text-muted-foreground hover:text-foreground absolute top-1/2 right-2 -translate-y-1/2 rounded p-0.5"
          >
            <X className="size-3.5" />
          </button>
        )}
      </div>
      <PopoverContent className="w-auto p-0" align="start">
        <div className="flex gap-1 border-b p-2">
          {[
            ["Today", today],
            ["Tomorrow", addDays(today, 1)],
            ["Next week", nextWeek],
          ].map(([label, v]) => (
            <Button key={label} type="button" size="sm" variant="ghost" onClick={() => pick(v)}>
              {label}
            </Button>
          ))}
        </div>
        <Calendar
          mode="single"
          selected={value ? fromISO(value) : undefined}
          defaultMonth={value ? fromISO(value) : fromISO(today)}
          weekStartsOn={((weekStartsOn + 1) % 7) as 0 | 1 | 2 | 3 | 4 | 5 | 6}
          onSelect={(d) => d && pick(toISO(d))}
        />
      </PopoverContent>
    </Popover>
  );
}

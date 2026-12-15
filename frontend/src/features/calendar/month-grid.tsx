"use client";

import { addDays, formatDay, todayIn } from "@/lib/dates";
import { cn } from "@/lib/utils";
import type { Occurrence } from "@/types";
import { EVENT_SWATCH } from "./colors";
import { occurrenceDays } from "./layout";

const MAX_VISIBLE = 3;

export function MonthGrid({
  firstDay,
  month,
  occurrences,
  tz,
  timeFormat,
  now,
  onSelectDay,
  onCreate,
  onOpen,
}: {
  firstDay: string;
  month: string; // YYYY-MM
  occurrences: Occurrence[];
  tz: string;
  timeFormat: string;
  now: Date;
  onSelectDay: (day: string) => void;
  onCreate: (day: string) => void;
  onOpen: (o: Occurrence) => void;
}) {
  const today = todayIn(tz, now);
  const days = Array.from({ length: 42 }, (_, i) => addDays(firstDay, i));
  const byDay = new Map<string, Occurrence[]>();
  for (const o of occurrences) for (const d of occurrenceDays(o, tz)) byDay.set(d, [...(byDay.get(d) ?? []), o]);
  const time = (iso: string) =>
    new Intl.DateTimeFormat(undefined, { timeZone: tz, hour: "numeric", minute: "2-digit", hour12: timeFormat === "12h" }).format(new Date(iso));

  return (
    <div className="bg-card ring-hairline overflow-hidden rounded-xl ring-1">
      <div className="border-hairline grid grid-cols-7 border-b">
        {days.slice(0, 7).map((d) => (
          <div key={d} className="text-muted-foreground px-2 py-2 text-center text-xs">
            {formatDay(d, { weekday: "short" })}
          </div>
        ))}
      </div>
      <div className="grid grid-cols-7">
        {days.map((d, i) => {
          const items = byDay.get(d) ?? [];
          const inMonth = d.startsWith(month);
          return (
            <div
              key={d}
              onDoubleClick={() => onCreate(d)}
              className={cn(
                "border-hairline flex min-h-24 flex-col gap-0.5 border-b p-1 sm:min-h-28",
                i % 7 !== 0 && "border-l",
                i >= 35 && "border-b-0",
                !inMonth && "bg-muted/30",
              )}
            >
              <button
                type="button"
                onClick={() => onSelectDay(d)}
                aria-label={`Open ${formatDay(d, { weekday: "long", day: "numeric", month: "long" })}`}
                className={cn(
                  "hover:bg-muted mb-0.5 flex size-6 items-center justify-center self-end rounded-full text-xs tabular-nums",
                  !inMonth && "text-muted-foreground",
                  d === today && "bg-brand text-brand-foreground hover:bg-brand font-medium",
                )}
              >
                {formatDay(d, { day: "numeric" })}
              </button>
              {items.slice(0, MAX_VISIBLE).map((o) => (
                <button
                  key={`${o.event_id}-${o.start}`}
                  type="button"
                  onClick={() => onOpen(o)}
                  className="hover:bg-muted flex items-center gap-1.5 truncate rounded px-1 py-px text-left text-[11px]"
                >
                  <span className={cn("size-1.5 shrink-0 rounded-full", EVENT_SWATCH[o.color] ?? EVENT_SWATCH.default)} />
                  {!o.all_day && <span className="text-muted-foreground tabular-nums">{time(o.start)}</span>}
                  <span className="truncate">{o.title}</span>
                </button>
              ))}
              {items.length > MAX_VISIBLE && (
                <button type="button" onClick={() => onSelectDay(d)} className="text-muted-foreground hover:text-foreground px-1 text-left text-[11px]">
                  {items.length - MAX_VISIBLE} more
                </button>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

"use client";

import { Repeat } from "lucide-react";
import { useEffect, useRef } from "react";
import { formatDay, minutesInDay, todayIn } from "@/lib/dates";
import { cn } from "@/lib/utils";
import type { Occurrence } from "@/types";
import { EVENT_STYLE } from "./colors";
import { isAllDayLike, layoutDay, occurrenceDays } from "./layout";

const HOUR_PX = 48;

export function TimeGrid({
  days,
  occurrences,
  tz,
  timeFormat,
  now,
  onSelectSlot,
  onOpen,
}: {
  days: string[];
  occurrences: Occurrence[];
  tz: string;
  timeFormat: string;
  now: Date;
  onSelectSlot: (day: string, time: string, allDay?: boolean) => void;
  onOpen: (o: Occurrence) => void;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const today = todayIn(tz, now);
  const allDay = occurrences.filter((o) => isAllDayLike(o, tz));
  const timed = occurrences.filter((o) => !isAllDayLike(o, tz));
  const nowMinutes = minutesInDay(now, tz);

  // Start scrolled to the morning (or to now, if later).
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = Math.max(0, (Math.min(nowMinutes, 8 * 60) / 60) * HOUR_PX - 16);
    // Only on mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const hourLabel = (h: number) =>
    new Intl.DateTimeFormat(undefined, { hour: "numeric", hour12: timeFormat === "12h", timeZone: "UTC" }).format(
      new Date(Date.UTC(2000, 0, 1, h)),
    );

  const cols = `3.5rem repeat(${days.length}, minmax(0, 1fr))`;

  return (
    <div className="bg-card ring-hairline overflow-hidden rounded-xl ring-1">
      {/* Day headers */}
      <div className="border-hairline grid border-b" style={{ gridTemplateColumns: cols }}>
        <div />
        {days.map((d) => (
          <div key={d} className="border-hairline border-l px-2 py-2 text-center">
            <div className="text-muted-foreground text-xs">{formatDay(d, { weekday: "short" })}</div>
            <div
              className={cn(
                "mx-auto mt-0.5 flex size-7 items-center justify-center rounded-full text-sm tabular-nums",
                d === today && "bg-brand text-brand-foreground font-medium",
              )}
            >
              {formatDay(d, { day: "numeric" })}
            </div>
          </div>
        ))}
      </div>
      {/* All-day row */}
      <div className="border-hairline grid border-b" style={{ gridTemplateColumns: cols }}>
        <div className="text-muted-foreground flex items-center justify-end pr-2 text-[10px]">all-day</div>
        {days.map((d) => {
          const items = allDay.filter((o) => occurrenceDays(o, tz).includes(d));
          return (
            <div
              key={d}
              className="hover:bg-muted/30 grid min-h-8 content-start gap-0.5 border-l border-hairline p-0.5"
              onDoubleClick={() => onSelectSlot(d, "00:00", true)}
            >
              {items.map((o) => (
                <button
                  key={`${o.event_id}-${o.start}`}
                  type="button"
                  onClick={() => onOpen(o)}
                  className={cn("truncate rounded border-l-2 px-1.5 py-0.5 text-left text-[11px]", EVENT_STYLE[o.color] ?? EVENT_STYLE.default)}
                >
                  {o.title}
                </button>
              ))}
            </div>
          );
        })}
      </div>
      {/* Hours */}
      <div
        ref={scroller}
        role="region"
        aria-label="Hours"
        tabIndex={0}
        className="focus-visible:ring-ring/50 relative max-h-[calc(100vh-17rem)] min-h-[420px] overflow-y-auto outline-none focus-visible:ring-3"
      >
        <div className="grid" style={{ gridTemplateColumns: cols, height: 24 * HOUR_PX }}>
          <div className="relative">
            {Array.from({ length: 24 }, (_, h) => (
              <div key={h} className="text-muted-foreground absolute right-2 -translate-y-1/2 text-[10px] tabular-nums" style={{ top: h * HOUR_PX }}>
                {h > 0 && hourLabel(h)}
              </div>
            ))}
          </div>
          {days.map((d) => {
            const blocks = layoutDay(d, timed.filter((o) => occurrenceDays(o, tz).includes(d)), tz);
            return (
              <div
                key={d}
                className="border-hairline relative border-l"
                onClick={(e) => {
                  if (e.target !== e.currentTarget) return;
                  const y = e.nativeEvent.offsetY;
                  const mins = Math.min(23 * 60 + 30, Math.floor((y / HOUR_PX) * 2) * 30);
                  onSelectSlot(d, `${String(Math.floor(mins / 60)).padStart(2, "0")}:${String(mins % 60).padStart(2, "0")}`);
                }}
              >
                {Array.from({ length: 24 }, (_, h) => (
                  <div key={h} className="border-hairline pointer-events-none absolute inset-x-0 border-t" style={{ top: h * HOUR_PX }} />
                ))}
                {blocks.map((b) => {
                  const height = ((b.bottom - b.top) / 60) * HOUR_PX;
                  return (
                    <button
                      key={`${b.occ.event_id}-${b.occ.start}`}
                      type="button"
                      onClick={() => onOpen(b.occ)}
                      className={cn(
                        "absolute overflow-hidden rounded-md border-l-2 px-1.5 py-0.5 text-left text-[11px] leading-tight outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        EVENT_STYLE[b.occ.color] ?? EVENT_STYLE.default,
                      )}
                      style={{
                        top: (b.top / 60) * HOUR_PX + 1,
                        height: height - 2,
                        left: `calc(${(b.col / b.cols) * 100}% + 2px)`,
                        width: `calc(${100 / b.cols}% - 4px)`,
                      }}
                    >
                      <span className="flex items-center gap-1 font-medium">
                        <span className="truncate">{b.occ.title}</span>
                        {b.occ.is_recurring && <Repeat className="size-2.5 shrink-0 opacity-60" />}
                      </span>
                      {height > 30 && (
                        <span className="block truncate opacity-70">
                          {new Intl.DateTimeFormat(undefined, { timeZone: tz, hour: "numeric", minute: "2-digit", hour12: timeFormat === "12h" }).format(new Date(b.occ.start))}
                          {b.occ.location && `, ${b.occ.location}`}
                        </span>
                      )}
                    </button>
                  );
                })}
                {d === today && (
                  <div className="pointer-events-none absolute inset-x-0 z-10 flex items-center" style={{ top: (nowMinutes / 60) * HOUR_PX }}>
                    <span className="bg-brand -ml-1 size-2 rounded-full" />
                    <span className="bg-brand h-px flex-1" />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

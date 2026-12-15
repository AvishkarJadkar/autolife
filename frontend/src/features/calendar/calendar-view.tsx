"use client";

import { useMediaQuery } from "@/hooks/use-media-query";
import { ChevronLeft, ChevronRight, Clock, Plus } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { ErrorState } from "@/components/common/empty-state";
import { Page } from "@/components/common/page";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useNow } from "@/hooks/use-now";
import { addDays, addMonths, dateToZoned, formatDay, formatInstant, startOfMonth, startOfWeek, todayIn } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { formatDuration } from "@/lib/time";
import type { Occurrence } from "@/types";
import { useFreeSlots, useOccurrences } from "./api";
import { EventDialog, type EventDialogState } from "./event-dialog";
import { rangeBounds } from "./layout";
import { MonthGrid } from "./month-grid";
import { TimeGrid } from "./time-grid";
import { useAutoCalendarSync } from "@/features/integrations/api";

type Mode = "day" | "week" | "month";
const MODES: Mode[] = ["day", "week", "month"];

export function CalendarView() {
  const user = useCurrentUser();
  useAutoCalendarSync();
  const tz = user.profile.timezone;
  const fmt = user.preferences.time_format;
  const wso = user.preferences.week_starts_on;
  const now = useNow();
  const today = todayIn(tz, now);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const isPhone = useMediaQuery("(max-width: 639px)");
  const mode = (MODES.find((m) => m === params.get("view")) ?? (isPhone ? "day" : "week")) as Mode;
  const anchor = /^\d{4}-\d{2}-\d{2}$/.test(params.get("date") ?? "") ? params.get("date")! : today;
  const linkedEvent = params.get("event");
  const [dialog, setDialog] = useState<EventDialogState>(null);

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    router.replace(`${pathname}${next.size ? `?${next}` : ""}`, { scroll: false });
  };

  let first: string;
  let last: string;
  let label: string;
  if (mode === "day") {
    first = last = anchor;
    label = formatDay(anchor, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  } else if (mode === "week") {
    first = startOfWeek(anchor, wso);
    last = addDays(first, 6);
    const sameMonth = first.slice(0, 7) === last.slice(0, 7);
    label = sameMonth
      ? formatDay(first, { month: "long", year: "numeric" })
      : `${formatDay(first, { month: "short" })} – ${formatDay(last, { month: "short", year: "numeric" })}`;
  } else {
    first = startOfWeek(startOfMonth(anchor), wso);
    last = addDays(first, 41);
    label = formatDay(startOfMonth(anchor), { month: "long", year: "numeric" });
  }
  const { start, end } = rangeBounds(first, last, tz);
  const occ = useOccurrences(start, end);

  const step = (dir: 1 | -1) => {
    const next = mode === "day" ? addDays(anchor, dir) : mode === "week" ? addDays(anchor, 7 * dir) : addMonths(anchor, dir);
    update({ date: next === today ? null : next });
  };

  const open = (o: Occurrence) => setDialog({ mode: "edit", eventId: o.event_id, occurrenceStart: o.is_recurring ? o.start : undefined });
  const days = Array.from({ length: mode === "day" ? 1 : 7 }, (_, i) => addDays(first, i));
  const dialogState: EventDialogState = dialog ?? (linkedEvent ? { mode: "edit", eventId: linkedEvent } : null);

  return (
    <Page className="max-w-6xl">
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <h1 className="font-display mr-auto text-[2rem] leading-tight">{label}</h1>
        <div className="flex items-center gap-1">
          <Button variant="outline" size="sm" onClick={() => update({ date: null })} disabled={anchor === today}>
            Today
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label="Previous" onClick={() => step(-1)}>
            <ChevronLeft />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label="Next" onClick={() => step(1)}>
            <ChevronRight />
          </Button>
        </div>
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          value={mode}
          onValueChange={(v) => v && update({ view: v === "week" ? null : v })}
          aria-label="Calendar view"
        >
          {MODES.map((m) => (
            <ToggleGroupItem key={m} value={m} className="px-3 capitalize">
              {m}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <Button onClick={() => setDialog({ mode: "create", day: anchor < today && mode !== "day" ? today : anchor })}>
          <Plus /> New event
        </Button>
      </div>

      {occ.isError ? (
        <ErrorState message={errorMessage(occ.error)} onRetry={() => occ.refetch()} />
      ) : (
        <div className={mode === "day" ? "grid gap-5 lg:grid-cols-[1fr_16rem]" : undefined}>
          <div className={occ.isFetching && !occ.data ? "opacity-60" : undefined} aria-busy={occ.isFetching}>
            {mode === "month" ? (
              <MonthGrid
                firstDay={first}
                month={startOfMonth(anchor).slice(0, 7)}
                occurrences={occ.data ?? []}
                tz={tz}
                timeFormat={fmt}
                now={now}
                onSelectDay={(d) => update({ view: "day", date: d === today ? null : d })}
                onCreate={(d) => setDialog({ mode: "create", day: d })}
                onOpen={open}
              />
            ) : (
              <TimeGrid
                key={`${mode}-${first}`}
                days={days}
                occurrences={occ.data ?? []}
                tz={tz}
                timeFormat={fmt}
                now={now}
                onSelectSlot={(day, time, allDay) => setDialog({ mode: "create", day, time, allDay })}
                onOpen={open}
              />
            )}
          </div>
          {mode === "day" && <FreeTime day={anchor} tz={tz} timeFormat={fmt} onPick={(time) => setDialog({ mode: "create", day: anchor, time })} />}
        </div>
      )}
      <p className="text-muted-foreground mt-3 text-xs">
        {mode === "month" ? "Double-click a day to add an event." : "Click an empty slot to add an event."} Times shown in {tz}.
      </p>

      <EventDialog
        state={dialogState}
        onClose={() => {
          setDialog(null);
          if (linkedEvent) update({ event: null });
        }}
      />
    </Page>
  );
}

function FreeTime({ day, tz, timeFormat, onPick }: { day: string; tz: string; timeFormat: string; onPick: (time: string) => void }) {
  const free = useFreeSlots(day);
  const today = todayIn(tz);
  return (
    <aside className="bg-card ring-hairline h-fit rounded-xl p-4 ring-1">
      <h2 className="font-display flex items-center gap-2 text-lg">
        <Clock className="text-brand size-4" /> Free time
      </h2>
      <p className="text-muted-foreground mt-0.5 text-xs">
        {free.data
          ? `${formatInstant(free.data.window_start, tz, timeFormat)}–${formatInstant(free.data.window_end, tz, timeFormat)} working hours`
          : "Within your working hours"}
      </p>
      <div className="mt-3 grid gap-1">
        {free.isPending ? (
          <p className="text-muted-foreground text-xs">Checking…</p>
        ) : free.isError ? (
          <p className="text-destructive text-xs">{errorMessage(free.error)}</p>
        ) : free.data.slots.length === 0 ? (
          <p className="text-muted-foreground text-xs">{day < today ? "This day has passed." : "No free blocks of 30 minutes or more."}</p>
        ) : (
          free.data.slots.map((s) => {
            const { time } = dateToZoned(s.start, tz);
            return (
              <button
                key={s.start}
                type="button"
                onClick={() => onPick(time)}
                className="hover:bg-muted flex items-center justify-between rounded-md px-2 py-1.5 text-left text-sm"
              >
                <span className="tabular-nums">
                  {formatInstant(s.start, tz, timeFormat)} – {formatInstant(s.end, tz, timeFormat)}
                </span>
                <span className="text-muted-foreground text-xs">{formatDuration(s.minutes)}</span>
              </button>
            );
          })
        )}
      </div>
    </aside>
  );
}

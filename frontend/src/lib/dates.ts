/**
 * Calendar-date helpers. Dates the backend treats as wall-clock values (task due dates,
 * journal days, habit logs) travel as "YYYY-MM-DD" strings and are never shifted by
 * timezone. Instants (reminders, events) are ISO strings with an offset.
 */
import { zonedParts } from "./time";

const pad = (n: number) => String(n).padStart(2, "0");

/** Today's date in `tz` as YYYY-MM-DD. */
export function todayIn(tz: string, at: Date = new Date()): string {
  const p = zonedParts(tz, at);
  return `${p.year}-${pad(p.month)}-${pad(p.day)}`;
}

/** Parse YYYY-MM-DD as a UTC-noon Date, safe for date arithmetic and formatting. */
export function parseDay(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d, 12));
}

export function dayToISO(d: Date): string {
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
}

export function addDays(iso: string, n: number): string {
  const d = parseDay(iso);
  d.setUTCDate(d.getUTCDate() + n);
  return dayToISO(d);
}

export function diffDays(a: string, b: string): number {
  return Math.round((parseDay(a).getTime() - parseDay(b).getTime()) / 86_400_000);
}

/** 0 = Monday … 6 = Sunday, matching the backend. */
export function weekdayIndex(iso: string): number {
  return (parseDay(iso).getUTCDay() + 6) % 7;
}

export function startOfWeek(iso: string, weekStartsOn: number): string {
  return addDays(iso, -((weekdayIndex(iso) - weekStartsOn + 7) % 7));
}

export function startOfMonth(iso: string): string {
  return `${iso.slice(0, 7)}-01`;
}

export function addMonths(iso: string, n: number): string {
  const d = parseDay(startOfMonth(iso));
  d.setUTCMonth(d.getUTCMonth() + n);
  return dayToISO(d);
}

const fmt = (opts: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat(undefined, { timeZone: "UTC", ...opts });

export function formatDay(iso: string, opts: Intl.DateTimeFormatOptions) {
  return fmt(opts).format(parseDay(iso));
}

/** "Today", "Tomorrow", "Yesterday", "Fri", "Mon 14 Dec", "14 Dec 2027". */
export function relativeDay(iso: string, today: string): string {
  const diff = diffDays(iso, today);
  if (diff === 0) return "Today";
  if (diff === 1) return "Tomorrow";
  if (diff === -1) return "Yesterday";
  if (diff > 1 && diff < 7) return formatDay(iso, { weekday: "long" });
  const sameYear = iso.slice(0, 4) === today.slice(0, 4);
  return formatDay(iso, { weekday: "short", day: "numeric", month: "short", ...(sameYear ? {} : { year: "numeric" }) });
}

/** UTC offset of `tz` at instant `at`, in minutes (e.g. +330 for Kolkata). */
function offsetMinutes(tz: string, at: Date): number {
  const p = zonedParts(tz, at);
  const asUTC = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute);
  return Math.round((asUTC - Math.floor(at.getTime() / 60_000) * 60_000) / 60_000);
}

/** Wall-clock date + "HH:MM" in `tz` → the instant, as a Date. Handles DST by re-checking. */
export function zonedToDate(day: string, time: string, tz: string): Date {
  const [y, m, d] = day.split("-").map(Number);
  const [hh, mm] = time.split(":").map(Number);
  const guess = Date.UTC(y, m - 1, d, hh, mm);
  let ts = guess - offsetMinutes(tz, new Date(guess)) * 60_000;
  ts = guess - offsetMinutes(tz, new Date(ts)) * 60_000;
  return new Date(ts);
}

/** Instant → { day: YYYY-MM-DD, time: HH:MM } in `tz`. */
export function dateToZoned(at: Date | string, tz: string): { day: string; time: string } {
  const p = zonedParts(tz, typeof at === "string" ? new Date(at) : at);
  return { day: `${p.year}-${pad(p.month)}-${pad(p.day)}`, time: `${pad(p.hour)}:${pad(p.minute)}` };
}

/** Minutes since local midnight for an instant in `tz`. */
export function minutesInDay(at: Date | string, tz: string): number {
  const p = zonedParts(tz, typeof at === "string" ? new Date(at) : at);
  return p.hour * 60 + p.minute;
}

export function formatInstant(
  at: string | Date,
  tz: string,
  timeFormat: string,
  opts: Intl.DateTimeFormatOptions = {},
): string {
  return new Intl.DateTimeFormat(undefined, {
    timeZone: tz,
    hour: "numeric",
    minute: "2-digit",
    hour12: timeFormat === "12h",
    ...opts,
  }).format(typeof at === "string" ? new Date(at) : at);
}

/** "Today 3:00 PM", "Tomorrow 9:00", "Mon 14 Dec 9:00". */
export function relativeInstant(at: string, tz: string, timeFormat: string, now = new Date()): string {
  const { day } = dateToZoned(at, tz);
  return `${relativeDay(day, todayIn(tz, now))} ${formatInstant(at, tz, timeFormat)}`;
}

export function hhmm(t: string | null | undefined): string {
  return t ? t.slice(0, 5) : "";
}

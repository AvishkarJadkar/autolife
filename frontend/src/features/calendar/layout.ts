import { addDays, dateToZoned, minutesInDay, zonedToDate } from "@/lib/dates";
import type { Occurrence } from "@/types";

export type DayBlock = {
  occ: Occurrence;
  top: number; // minutes from local midnight
  bottom: number;
  col: number;
  cols: number;
  continuesBefore: boolean;
  continuesAfter: boolean;
};

/** UTC bounds of local days [first, last] in `tz`. */
export function rangeBounds(first: string, last: string, tz: string) {
  return { start: zonedToDate(first, "00:00", tz), end: zonedToDate(addDays(last, 1), "00:00", tz) };
}

/** Days (YYYY-MM-DD, local) an occurrence touches. End is exclusive. */
export function occurrenceDays(o: Occurrence, tz: string): string[] {
  const first = dateToZoned(o.start, tz).day;
  const endAt = new Date(new Date(o.end).getTime() - 1);
  const last = dateToZoned(endAt, tz).day;
  const days = [first];
  for (let d = first; d < last && days.length < 62; ) {
    d = addDays(d, 1);
    days.push(d);
  }
  return days;
}

export function isAllDayLike(o: Occurrence, tz: string): boolean {
  return o.all_day || occurrenceDays(o, tz).length > 1;
}

/** Position timed occurrences within one local day, splitting overlaps into columns. */
export function layoutDay(day: string, occs: Occurrence[], tz: string): DayBlock[] {
  const dayStart = zonedToDate(day, "00:00", tz).getTime();
  const dayEnd = zonedToDate(addDays(day, 1), "00:00", tz).getTime();
  const blocks: DayBlock[] = occs
    .map((occ) => {
      const s = new Date(occ.start).getTime();
      const e = new Date(occ.end).getTime();
      const top = s <= dayStart ? 0 : minutesInDay(occ.start, tz);
      const bottom = e >= dayEnd ? 24 * 60 : minutesInDay(occ.end, tz);
      return {
        occ,
        top,
        bottom: Math.max(bottom, top + 20), // keep short events clickable
        col: 0,
        cols: 1,
        continuesBefore: s < dayStart,
        continuesAfter: e > dayEnd,
      };
    })
    .sort((a, b) => a.top - b.top || b.bottom - a.bottom);

  // Cluster overlapping blocks, then greedily assign columns within each cluster.
  let cluster: DayBlock[] = [];
  let clusterEnd = -1;
  const flush = () => {
    const colEnds: number[] = [];
    for (const b of cluster) {
      let c = colEnds.findIndex((end) => end <= b.top);
      if (c === -1) c = colEnds.push(0) - 1;
      colEnds[c] = b.bottom;
      b.col = c;
    }
    for (const b of cluster) b.cols = colEnds.length;
    cluster = [];
  };
  for (const b of blocks) {
    if (cluster.length && b.top >= clusterEnd) flush();
    cluster.push(b);
    clusterEnd = Math.max(clusterEnd, b.bottom);
  }
  if (cluster.length) flush();
  return blocks;
}

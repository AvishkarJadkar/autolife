/**
 * The example week the landing page's point cloud is built from. Illustration only: it is labelled
 * as an example wherever it shows, and every figure on the page is computed from it, so the
 * picture, the readout and the callouts always agree.
 */

export const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
export const FIRST_HOUR = 8;
export const LAST_HOUR = 20;

/** [day, start hour, end hour] */
export const MEETINGS: [number, number, number][] = [
  [0, 9, 10],
  [0, 11, 12],
  [0, 15, 16],
  [1, 9.5, 10],
  [1, 11, 12.5],
  [1, 16, 17],
  [2, 10, 11],
  [2, 13, 15],
  [3, 9, 11],
  [3, 11.5, 12],
  [3, 14, 15],
  [3, 16, 17.5],
  [4, 10, 11],
  [4, 15, 16],
  [5, 11, 12],
];

/** Tasks due: [day, hour] */
export const TASKS: [number, number][] = [
  [1, 17.5],
  [3, 12.5],
  [4, 17],
];

/** Reminders: [day, hour] */
export const REMINDERS: [number, number][] = [
  [0, 19],
  [2, 8.5],
  [5, 9.5],
];

/** Free time the assistant found for focus work: [day, start, end] */
export const FOUND: [number, number, number][] = [
  [1, 13, 15.5],
  [4, 11.5, 14],
];

const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

export const WEEK = {
  meetings: MEETINGS.length,
  meetingHours: sum(MEETINGS.map(([, s, e]) => e - s)),
  tasksDue: TASKS.length,
  reminders: REMINDERS.length,
  foundBlocks: FOUND.length,
  foundHours: sum(FOUND.map(([, s, e]) => e - s)),
};

export function hoursOn(day: number) {
  return sum(MEETINGS.filter(([d]) => d === day).map(([, s, e]) => e - s));
}

/** 13.5 → "13:30" */
export function clock(h: number) {
  const m = Math.round((h % 1) * 60);
  return `${Math.floor(h)}:${String(m).padStart(2, "0")}`;
}

/** 2.5 → "2.5", 3 → "3" */
export function figure(n: number) {
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

"use client";

import { useState } from "react";
import { figure, WEEK } from "./week-data";
import { type Layers, WeekCloud } from "./week-cloud";

const SWITCHES: { key: keyof Layers; name: string; line: string; value: string; unit: string; found?: boolean }[] = [
  { key: "calendar", name: "Calendar", line: "Meetings and events", value: String(WEEK.meetings), unit: "events" },
  { key: "tasks", name: "Tasks", line: "Due this week", value: String(WEEK.tasksDue), unit: "due" },
  { key: "reminders", name: "Reminders", line: "Sent by the server, on time", value: String(WEEK.reminders), unit: "set" },
  {
    key: "found",
    name: "Free time found",
    line: "Blocks the assistant can plan into",
    value: figure(WEEK.foundHours),
    unit: "h",
    found: true,
  },
];

/** Layers as working switches: each one shows or hides its part of the week beside it. */
export function LayersView() {
  const [layers, setLayers] = useState<Layers>({ calendar: true, tasks: true, reminders: true, found: true });

  return (
    <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-16">
      <div>
        <h2 className="landing-h2 reveal max-w-[14ch]">Your whole week, one picture</h2>
        <p className="landing-lead reveal mt-5 max-w-md">
          Calendar, tasks and reminders share one record, so the assistant sees them together.
        </p>
        <ul className="rule-t mt-10">
          {SWITCHES.map((s) => (
            <li key={s.key} className="reveal rule-b">
              <label className="layer-switch">
                <span className="min-w-0">
                  <span className="block font-normal">{s.name}</span>
                  <span className="text-muted-foreground block text-sm">{s.line}</span>
                </span>
                <span className="num text-lg">
                  {s.value}
                  <span className="u">&thinsp;{s.unit}</span>
                </span>
                <input
                  type="checkbox"
                  role="switch"
                  className="peer sr-only"
                  checked={layers[s.key]}
                  onChange={(e) => setLayers((l) => ({ ...l, [s.key]: e.target.checked }))}
                />
                <span aria-hidden className="layer-switch__track" />
              </label>
            </li>
          ))}
        </ul>
      </div>
      <figure className="reveal">
        <div className="ticks">
          <WeekCloud className="h-[340px] sm:h-[460px]" layers={layers} centerY={0.56} zoom={1.3} yaw={-0.35} pitch={0.72} />
        </div>
        <figcaption className="text-muted-foreground mt-3 flex flex-wrap justify-between gap-x-6 gap-y-1 text-sm">
          <span>An example week, Monday to Sunday</span>
          <span>Turning once every two minutes</span>
        </figcaption>
      </figure>
    </div>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, Check, LoaderCircle } from "lucide-react";
import { LogoMark } from "@/components/brand/logo";
import { cn } from "@/lib/utils";

const PROMPT = "Plan my day around my meetings, and remind me to call Mom tonight.";

const STEPS = [
  { label: "Read today’s calendar", detail: "3 meetings" },
  { label: "Checked open tasks", detail: "1 due today" },
  { label: "Created a reminder", detail: "Call Mom, 7:00 pm" },
];

const BLOCKS = [
  { time: "10:00 to 11:30", title: "Finish the quarterly report" },
  { time: "14:00 to 15:00", title: "Review pull requests" },
];

/**
 * The script, as phases. Each phase holds for its time, then the next begins.
 * 0 idle, 1 typing, 2 sent, 3 to 5 a step running, 6 steps done, 7 reply, 8 asks for approval,
 * 9 approve pressed, 10 approved, 11 clearing.
 */
const HOLD = [800, 0, 450, 700, 700, 700, 350, 900, 1700, 380, 4800, 650];
const PENDING = 8;
const TYPE_MS = 26;

/**
 * An example run of the assistant, built from the app's parts. Decorative: `inert` keeps it out
 * of the accessibility tree and focus order, and the caption says what it shows. It plays only
 * while on screen, picking up from the approval step; under reduced motion it stands still there.
 */
export function AssistantDemo() {
  // Starts at the approval step, so the panel is never empty before it plays.
  const [phase, setPhase] = useState(PENDING);
  const [typed, setTyped] = useState(0);
  const [active, setActive] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  // Play only while visible, in a visible tab, and when motion is welcome.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    let inView = false;
    const update = () => {
      const on = inView && !document.hidden && !reduce.matches;
      setActive(on);
      if (reduce.matches) {
        setPhase(PENDING);
        setTyped(0);
      }
    };
    const io = new IntersectionObserver(
      (entries) => {
        inView = entries[0]?.isIntersecting ?? false;
        update();
      },
      { threshold: 0.35 },
    );
    io.observe(el);
    document.addEventListener("visibilitychange", update);
    reduce.addEventListener("change", update);
    update();
    return () => {
      io.disconnect();
      document.removeEventListener("visibilitychange", update);
      reduce.removeEventListener("change", update);
    };
  }, []);

  useEffect(() => {
    if (!active) return;
    if (phase === 1) {
      if (typed < PROMPT.length) {
        const id = window.setTimeout(() => setTyped((n) => n + 1), TYPE_MS);
        return () => window.clearTimeout(id);
      }
      const id = window.setTimeout(() => setPhase(2), 380);
      return () => window.clearTimeout(id);
    }
    const id = window.setTimeout(() => {
      if (phase === HOLD.length - 1) {
        setTyped(0);
        setPhase(0);
      } else {
        setPhase(phase + 1);
      }
    }, HOLD[phase]);
    return () => window.clearTimeout(id);
  }, [active, phase, typed]);

  const clearing = phase === 11;
  const sent = phase >= 2;
  const composer = phase === 1 ? PROMPT.slice(0, typed) : "";
  const stepState = (i: number) => (phase >= 4 + i ? "done" : phase === 3 + i ? "running" : "waiting");
  const approved = phase >= 10;

  return (
    <figure className="w-full min-w-0">
      <div ref={box} inert className="demo-panel ticks relative w-full select-none">
        <div className="flex items-center justify-between px-5 pt-4 pb-3">
          <span className="font-display text-[1.375rem] leading-none font-normal">Today</span>
          <span className="text-muted-foreground inline-flex items-center gap-2 text-xs tabular-nums">
            <span className={cn("led", phase >= 1 && phase < 10 && "led--on")} />
            Tuesday, 7:40 am
          </span>
        </div>

        <div className={cn("well mx-3 space-y-4 p-4 transition-opacity duration-500", clearing && "opacity-0")}>
          <div className="flex justify-end">
            <p
              className={cn(
                "bg-secondary text-secondary-foreground max-w-[88%] rounded-2xl rounded-br-md px-3.5 py-2 text-sm leading-relaxed",
                "demo-in",
                sent && "is-in",
              )}
            >
              {PROMPT}
            </p>
          </div>

          <div className="flex gap-3">
            <LogoMark className={cn("mt-0.5 size-6 shrink-0", "demo-in", phase >= 3 && "is-in")} />
            <div className="min-w-0 flex-1 space-y-3">
              <ul className="space-y-1.5">
                {STEPS.map((s, i) => {
                  const st = stepState(i);
                  return (
                    <li key={s.label} className={cn("flex items-center gap-2 text-sm", "demo-in", st !== "waiting" && "is-in")}>
                      <span className="flex size-3.5 shrink-0 items-center justify-center">
                        {st === "running" ? (
                          <LoaderCircle className="text-muted-foreground size-3.5 animate-spin" />
                        ) : (
                          <Check className="text-success size-3.5" strokeWidth={2.5} />
                        )}
                      </span>
                      <span className="shrink-0 whitespace-nowrap">{s.label}</span>
                      <span className="text-muted-foreground truncate">{s.detail}</span>
                    </li>
                  );
                })}
              </ul>

              <p className={cn("text-sm leading-relaxed", "demo-in", phase >= 7 && "is-in")}>
                You’re free this morning and after lunch. Two focus blocks fit; nothing else moves.
              </p>

              <div
                className={cn(
                  "bg-card ring-hairline rounded-xl p-3.5 ring-1 transition-[box-shadow] duration-500",
                  "demo-in",
                  phase >= 8 && "is-in",
                  approved && "ring-success/40",
                )}
              >
                <div className="mb-2.5 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <span className="text-sm font-medium">
                    {approved ? "Added 2 events to your calendar" : "Add 2 events to your calendar"}
                  </span>
                  <span className={cn("text-xs", approved ? "text-success" : "text-muted-foreground")}>
                    {approved ? "Approved" : "Needs your approval"}
                  </span>
                </div>
                <ul className="space-y-1.5">
                  {BLOCKS.map((b) => (
                    <li key={b.title} className="flex items-center gap-3 text-sm">
                      <span className="bg-brand h-4 w-0.5 shrink-0 rounded-full" />
                      <span className="text-muted-foreground w-[7.25rem] shrink-0 tabular-nums">{b.time}</span>
                      <span className="truncate">{b.title}</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-3 flex h-7 items-center gap-2">
                  {approved ? (
                    <span className="text-muted-foreground inline-flex items-center gap-1.5 text-xs">
                      <Check className="text-success size-3.5" strokeWidth={2.5} />
                      Done. Your other events are unchanged.
                    </span>
                  ) : (
                    <>
                      <span
                        className={cn(
                          "bg-brand text-brand-foreground rounded-full px-3 py-1.5 text-xs font-medium transition-transform duration-150",
                          phase === 9 && "scale-95",
                        )}
                      >
                        Approve
                      </span>
                      <span className="ring-hairline rounded-full px-3 py-1.5 text-xs font-medium ring-1">Not now</span>
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 px-4 py-3">
          <span className={cn("min-w-0 flex-1 truncate text-sm", composer ? "text-foreground" : "text-muted-foreground")}>
            {composer || "Ask anything…"}
            {phase === 1 && <span className="caret" />}
          </span>
          <span className="bg-brand text-brand-foreground flex size-7 items-center justify-center rounded-full">
            <ArrowUp className="size-4" />
          </span>
        </div>
      </div>
      <figcaption className="text-muted-foreground mt-3 text-xs">
        An example. The assistant reads your real schedule and tasks, then asks before changing your
        calendar.
      </figcaption>
    </figure>
  );
}

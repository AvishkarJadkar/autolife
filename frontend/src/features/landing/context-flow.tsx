"use client";

import {
  Bell,
  CalendarDays,
  Check,
  ListChecks,
  type LucideIcon,
  Mail,
  NotebookPen,
  Pause,
  Play,
  Reply,
  Sparkles,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { LogoMark } from "@/components/brand/logo";
import { clock, DAYS, FOUND, MEETINGS, REMINDERS, TASKS, WEEK } from "./week-data";

/**
 * Sources connect one by one and count up; their items travel as dots into the assistant; the
 * assistant sends lime dots on to the plan, and each one that lands fills a row. An illustration of
 * an example account, labelled as such. Lines, dots and pulses are drawn on one canvas, measured
 * from the DOM so the same code serves the side-by-side and stacked layouts.
 */

type Source = { name: string; icon: LucideIcon; count: number; unit: string; color: string };

const SOURCES: Source[] = [
  { name: "Gmail", icon: Mail, count: 1284, unit: "emails", color: "--chart-4" },
  { name: "Google Calendar", icon: CalendarDays, count: WEEK.meetings, unit: "events this week", color: "--chart-1" },
  { name: "Tasks", icon: ListChecks, count: 42, unit: "open tasks", color: "--chart-3" },
  { name: "Reminders", icon: Bell, count: 18, unit: "reminders", color: "--chart-5" },
  { name: "Journal", icon: NotebookPen, count: 212, unit: "entries", color: "--chart-2" },
];

const day = (d: number) => DAYS[d].slice(0, 3);
const at = (h: number) => clock(h).padStart(5, "0");
const [focusDay, focusStart, focusEnd] = FOUND[0];
const longest = MEETINGS.filter(([d]) => d === focusDay).reduce((a, m) => (m[2] - m[1] > a[2] - a[1] ? m : a));

type Row = { text: string; meta: string; found?: boolean };
type Section = { title: string; icon: LucideIcon; rows: Row[] };

const SECTIONS: Section[] = [
  {
    title: "Schedule",
    icon: CalendarDays,
    rows: [
      { text: "Project review", meta: `${day(longest[0])} ${at(longest[1])}` },
      { text: "Focus block, found", meta: `${day(focusDay)} ${at(focusStart)}–${at(focusEnd)}`, found: true },
    ],
  },
  {
    title: "Priority tasks",
    icon: ListChecks,
    rows: [
      { text: "Submit the assignment", meta: `${day(TASKS[0][0])} ${at(TASKS[0][1])}` },
      { text: "Pay the electricity bill", meta: `${day(TASKS[1][0])} ${at(TASKS[1][1])}` },
    ],
  },
  {
    title: "Follow-ups",
    icon: Reply,
    rows: [
      { text: "Reply to Rahul", meta: "Draft ready" },
      { text: "Send the deck to Akash", meta: "Promised for Fri" },
    ],
  },
  {
    title: "Reminders",
    icon: Bell,
    rows: [
      { text: "Call Mom", meta: `${day(REMINDERS[0][0])} ${at(REMINDERS[0][1])}` },
      { text: "Review weekly goals", meta: `${day(REMINDERS[1][0])} ${at(REMINDERS[1][1])}` },
    ],
  },
];

const fmt = (n: number) => n.toLocaleString("en-US");
const easeOut = (t: number) => 1 - (1 - t) ** 3;

// Timeline, in ms of play time.
const CONNECT_AT = 300;
const CONNECT_GAP = 650;
const COUNT_FOR = 1500;
const SRC_TRAVEL = 1150;
const OUT_TRAVEL = 950;

type Pt = { x: number; y: number };
type Path = { a: Pt; b: Pt };
type Dot = { path: number; out: boolean; born: number; travel: number };

export function ContextFlow() {
  const root = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [paused, setPaused] = useState(false);
  const pausedRef = useRef(false);
  const kick = useRef<() => void>(() => {});

  const togglePause = () => {
    pausedRef.current = !pausedRef.current;
    setPaused(pausedRef.current);
    kick.current();
  };

  useEffect(() => {
    const el = root.current;
    const cv = canvas.current;
    const ctx = cv?.getContext("2d");
    if (!el || !cv || !ctx) return;

    const sourceEls = [...el.querySelectorAll<HTMLElement>("[data-source]")];
    const countEls = sourceEls.map((s) => s.querySelector<HTMLElement>("[data-count]"));
    const hubEl = el.querySelector<HTMLElement>("[data-hub]");
    const sectionEls = [...el.querySelectorAll<HTMLElement>("[data-section]")];
    const rowEls = sectionEls.map((s) => [...s.querySelectorAll<HTMLElement>("[data-row]")]);
    if (!hubEl) return;

    // Colours come from the theme and are read again when it changes.
    let colors = { line: "", lime: "", hub: "", src: [] as string[] };
    const readColors = () => {
      const cs = getComputedStyle(el);
      const v = (n: string) => cs.getPropertyValue(n).trim();
      colors = { line: v("--foreground"), lime: v("--brand"), hub: v("--foreground"), src: SOURCES.map((s) => v(s.color)) };
    };
    readColors();

    // Geometry, relative to the root.
    let W = 0;
    let H = 0;
    let hub: Pt & { r: number } = { x: 0, y: 0, r: 0 };
    let srcPaths: Path[] = [];
    let outPaths: Path[] = [];
    const measure = () => {
      const box = el.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = box.width;
      H = box.height;
      cv.width = Math.round(W * dpr);
      cv.height = Math.round(H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const rel = (r: DOMRect) => ({ l: r.left - box.left, t: r.top - box.top, r: r.right - box.left, b: r.bottom - box.top });
      const h = rel(hubEl.getBoundingClientRect());
      hub = { x: (h.l + h.r) / 2, y: (h.t + h.b) / 2, r: (h.r - h.l) / 2 };
      const side = sourceEls.length > 0 && rel(sourceEls[0].getBoundingClientRect()).r < h.l;
      const toHub = (p: Pt): Pt => {
        const dx = p.x - hub.x;
        const dy = p.y - hub.y;
        const d = Math.hypot(dx, dy) || 1;
        return { x: hub.x + (dx / d) * (hub.r + 4), y: hub.y + (dy / d) * (hub.r + 4) };
      };
      srcPaths = sourceEls.map((s) => {
        const r = rel(s.getBoundingClientRect());
        const a = side ? { x: r.r, y: (r.t + r.b) / 2 } : { x: (r.l + r.r) / 2, y: r.b };
        return { a, b: toHub(a) };
      });
      // One line per section, fanned evenly along the panel's near edge.
      const panelEl = el.querySelector<HTMLElement>("[data-panel]");
      const panel = panelEl ? rel(panelEl.getBoundingClientRect()) : { l: W, t: 0, r: W, b: H };
      const n = sectionEls.length;
      outPaths = sectionEls.map((_, j) => {
        const f = n > 1 ? 0.18 + (0.64 * j) / (n - 1) : 0.5;
        const b = side
          ? { x: panel.l, y: panel.t + (panel.b - panel.t) * f }
          : { x: panel.l + (panel.r - panel.l) * f, y: panel.t };
        return { a: toHub(b), b };
      });
    };

    // State.
    let clockMs = 0;
    let last = 0;
    let raf = 0;
    let visible = false;
    let started = false;
    let dots: Dot[] = [];
    const nextEmit = SOURCES.map(() => Infinity);
    let nextOut = Infinity;
    let hubLive = false;
    let pulse = 0;
    const flash = sectionEls.map(() => 0);
    const filled = sectionEls.map(() => 0);
    const srcState = SOURCES.map(() => "wait");
    let extraMail = 0;
    let nextMail = Infinity;

    // Text is written only when it changes: every write forces the page to lay out again.
    const shownCount = SOURCES.map(() => -1);
    const setCount = (i: number, value: number) => {
      if (shownCount[i] === value) return;
      shownCount[i] = value;
      const c = countEls[i];
      if (c) c.textContent = fmt(value);
    };
    const setSource = (i: number, state: string) => {
      if (srcState[i] === state) return;
      srcState[i] = state;
      sourceEls[i].dataset.state = state;
    };
    const fillRow = (s: number) => {
      const row = rowEls[s][filled[s]];
      if (!row) return;
      row.dataset.filled = "true";
      filled[s] += 1;
      flash[s] = 1;
    };
    const finishAll = () => {
      SOURCES.forEach((src, i) => {
        setSource(i, "done");
        setCount(i, src.count);
      });
      sectionEls.forEach((_, s) => {
        while (filled[s] < rowEls[s].length) fillRow(s);
        flash[s] = 0;
      });
    };

    const step = (dt: number) => {
      clockMs += dt;
      const t = clockMs;

      // Sources connect, count up, then send.
      SOURCES.forEach((src, i) => {
        const at = CONNECT_AT + i * CONNECT_GAP;
        if (t < at) return;
        const k = Math.min(1, (t - at) / COUNT_FOR);
        setSource(i, k < 1 ? "count" : "done");
        setCount(i, Math.round(easeOut(k) * src.count) + (i === 0 ? extraMail : 0));
        if (nextEmit[i] === Infinity) nextEmit[i] = t + 180;
        if (t >= nextEmit[i]) {
          dots.push({ path: i, out: false, born: t, travel: SRC_TRAVEL * (0.9 + Math.random() * 0.25) });
          nextEmit[i] = t + 600 + Math.random() * 700;
        }
      });

      // Once everything is connected, a new email arrives now and then.
      if (srcState[0] === "done") {
        if (nextMail === Infinity) nextMail = t + 3200;
        if (t >= nextMail) {
          extraMail += 1;
          setCount(0, SOURCES[0].count + extraMail);
          nextMail = t + 3200 + Math.random() * 2600;
        }
      }

      // The assistant sends on to the plan, sections that still have empty rows first.
      if (hubLive && t >= nextOut) {
        const open = sectionEls.map((_, s) => s).filter((s) => filled[s] < rowEls[s].length);
        const pool = open.length ? open : sectionEls.map((_, s) => s);
        dots.push({ path: pool[Math.floor(Math.random() * pool.length)], out: true, born: t, travel: OUT_TRAVEL });
        nextOut = t + (open.length ? 430 : 520 + Math.random() * 500);
      }

      // Arrivals.
      dots = dots.filter((d) => {
        if (t - d.born < d.travel) return true;
        if (d.out) {
          if (filled[d.path] < rowEls[d.path].length) fillRow(d.path);
          else flash[d.path] = Math.max(flash[d.path], 0.5);
        } else {
          pulse = 1;
          if (!hubLive) {
            hubLive = true;
            nextOut = t + 200;
            hubEl.dataset.live = "true";
          }
        }
        return false;
      });

      pulse = Math.max(0, pulse - dt / 700);
      flash.forEach((f, s) => {
        if (f === 0) return;
        flash[s] = Math.max(0, f - dt / 900);
        sectionEls[s].style.setProperty("--flash", flash[s].toFixed(2));
      });
    };

    const line = (p: Path, alpha: number) => {
      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.moveTo(p.a.x, p.a.y);
      ctx.lineTo(p.b.x, p.b.y);
      ctx.stroke();
    };
    const draw = () => {
      ctx.clearRect(0, 0, W, H);
      ctx.lineWidth = 1;
      ctx.setLineDash([1.5, 4]);
      ctx.strokeStyle = colors.line;
      srcPaths.forEach((p, i) => line(p, srcState[i] === "wait" ? 0.16 : 0.32));
      outPaths.forEach((p) => line(p, hubLive ? 0.32 : 0.16));
      ctx.setLineDash([]);

      for (const d of dots) {
        const p = d.out ? outPaths[d.path] : srcPaths[d.path];
        if (!p) continue;
        const k = Math.min(1, (clockMs - d.born) / d.travel);
        const e = k * k * (3 - 2 * k);
        const x = p.a.x + (p.b.x - p.a.x) * e;
        const y = p.a.y + (p.b.y - p.a.y) * e;
        ctx.globalAlpha = Math.min(1, k * 6, (1 - k) * 8);
        ctx.fillStyle = d.out ? colors.lime : colors.src[d.path];
        ctx.beginPath();
        ctx.arc(x, y, d.out ? 3 : 2.6, 0, Math.PI * 2);
        ctx.fill();
      }

      if (pulse > 0) {
        ctx.globalAlpha = pulse * 0.35;
        ctx.strokeStyle = colors.lime;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(hub.x, hub.y, hub.r + 6 + (1 - pulse) * 16, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    };

    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    const playing = () => visible && !pausedRef.current && !reduce.matches && !document.hidden;
    const frame = (now: number) => {
      raf = 0;
      if (!playing()) return;
      const dt = last ? Math.min(64, now - last) : 16;
      last = now;
      step(dt);
      draw();
      raf = requestAnimationFrame(frame);
    };
    const resume = () => {
      if (reduce.matches) {
        // One still picture: everything connected and planned, no dots.
        finishAll();
        hubLive = true;
        hubEl.dataset.live = "true";
        dots = [];
        draw();
        return;
      }
      if (playing() && !raf) {
        started = true;
        last = 0;
        raf = requestAnimationFrame(frame);
      } else if (started) {
        draw();
      }
    };
    kick.current = resume;

    measure();
    draw();
    const ro = new ResizeObserver(() => {
      measure();
      draw();
    });
    ro.observe(el);
    const io = new IntersectionObserver(
      ([entry]) => {
        visible = entry.isIntersecting;
        resume();
      },
      { threshold: 0.25 },
    );
    io.observe(el);
    const onVisibility = () => resume();
    document.addEventListener("visibilitychange", onVisibility);
    reduce.addEventListener("change", resume);
    const themeWatch = new MutationObserver(() => {
      readColors();
      draw();
    });
    themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    resume();

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      themeWatch.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      reduce.removeEventListener("change", resume);
      kick.current = () => {};
    };
  }, []);

  return (
    <div>
      <div ref={root} className="flow">
        <canvas ref={canvas} aria-hidden className="flow__canvas" />

        <ul className="flow__sources" aria-label="Connected sources, example account">
          {SOURCES.map((s) => (
            <li key={s.name} data-source data-state="wait" className="flow-source">
              <span className="flow-source__icon" aria-hidden>
                <s.icon className="size-[18px]" />
              </span>
              <span className="min-w-0">
                <span className="block truncate text-sm">{s.name}</span>
                <span className="flow-source__status">
                  <span className="flow-source__wait">Connecting…</span>
                  <span className="flow-source__count num">
                    <span data-count>0</span> {s.unit}
                  </span>
                </span>
              </span>
              <span className="flow-source__check" aria-hidden>
                <Check className="size-3" strokeWidth={3} />
              </span>
            </li>
          ))}
        </ul>

        <div className="flow__hub-cell">
          <div data-hub className="flow__hub">
            <LogoMark className="size-9" />
          </div>
        </div>

        <div data-panel className="flow__panel ticks">
          <p className="flow__panel-title">
            <Sparkles aria-hidden className="text-brand size-4" />
            This week, organised
          </p>
          <div className="flow__sections">
            {SECTIONS.map((sec) => (
              <section key={sec.title} data-section className="flow-section">
                <h3 className="flow-section__title">
                  <sec.icon aria-hidden className="size-3.5" />
                  {sec.title}
                </h3>
                <ul className="grid gap-2">
                  {sec.rows.map((r) => (
                    <li key={r.text} data-row className="flow-row">
                      <span className="flow-row__skeleton" aria-hidden>
                        <i />
                        <i />
                      </span>
                      <span className="flow-row__content">
                        <span className={r.found ? "flow-row__dot is-found" : "flow-row__dot"} aria-hidden />
                        <span className="min-w-0">
                          <span className="block truncate">{r.text}</span>
                          <span className="flow-row__meta num">{r.meta}</span>
                        </span>
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </div>
      </div>

      <div className="text-muted-foreground mt-6 flex items-center justify-between gap-4 text-sm">
        <p>An example account. Gmail and Google Calendar connect only when you choose to.</p>
        <button
          type="button"
          onClick={togglePause}
          aria-label={paused ? "Play the animation" : "Pause the animation"}
          className="flow__pause"
        >
          {paused ? <Play aria-hidden className="size-3.5" /> : <Pause aria-hidden className="size-3.5" />}
        </button>
      </div>
    </div>
  );
}

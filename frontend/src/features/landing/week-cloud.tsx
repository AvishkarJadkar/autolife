"use client";

import { useEffect, useLayoutEffect, useRef } from "react";
import { cn } from "@/lib/utils";
import { FIRST_HOUR, FOUND, LAST_HOUR, MEETINGS, REMINDERS, TASKS } from "./week-data";

/**
 * Hallmark "Vantage": an example week, scanned as points. Each day is a strip of ground from 8:00
 * to 20:00; meetings stand up as blocks, tasks due as thin towers, reminders as small cones, and
 * the free time the assistant found is lime. It turns slowly; a sweep passes every few seconds and
 * lifts the points it touches toward white. Points only: no lines between them, no glow.
 * Pauses off screen and in a hidden tab; one still frame under reduced motion. Decorative.
 */

export type Layers = { calendar: boolean; tasks: boolean; reminders: boolean; found: boolean };
const ALL_ON: Layers = { calendar: true, tasks: true, reminders: true, found: true };

export type Callout = {
  /** Where the leader points: a day, an hour and a height above the ground (world units). */
  day: number;
  hour: number;
  lift: number;
  label: string;
  value: string;
  unit: string;
  found?: boolean;
};

// Point kinds and classes.
const SURFACE = 0;
const WALL = 1;
const TOWER = 2;
const GROUND = 0;
const MEETING = 1;
const TASK = 2;
const REMINDER = 3;
const FREE = 4;

const DAY_GAP = 20;
const HALF_BAND = 7;
const HOUR_DEPTH = 6.5;
const MID_HOUR = (FIRST_HOUR + LAST_HOUR) / 2;
const BLOCK = 4.6;
const TOWER_TOP = 12;
const LIFT = 1.55; // heights read better a little exaggerated
const REVOLUTION_S = 120;
const SWEEP_MS = 6200;
const SWEEP_HOLD_MS = 1300;
const SWEEP_FROM = -82;
const SWEEP_TO = 82;
const SHADES = 12;
const ALPHAS = 4;

const dayX = (d: number) => (d - 3) * DAY_GAP;
const hourZ = (h: number) => (h - MID_HOUR) * HOUR_DEPTH;

function seeded(seed: number) {
  let a = seed;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const smooth = (a: number, b: number, x: number) => {
  const t = Math.max(0, Math.min(1, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

/**
 * Resolve a colour token to sRGB 0 to 255. Browsers may report a custom property in another space
 * (Chrome gives oklch tokens back as lab()), so the colour is painted on a 1px canvas and read back.
 */
let probe: CanvasRenderingContext2D | null = null;
function tokenRgb(el: Element, name: string, fallback: [number, number, number]): [number, number, number] {
  const raw = getComputedStyle(el).getPropertyValue(name).trim();
  if (!raw) return fallback;
  probe ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  if (!probe) return fallback;
  probe.clearRect(0, 0, 1, 1);
  probe.fillStyle = "#000";
  probe.fillStyle = raw;
  probe.fillRect(0, 0, 1, 1);
  const [r, g, b] = probe.getImageData(0, 0, 1, 1).data;
  return [r, g, b];
}

const mix = (a: number[], b: number[], t: number) => a.map((v, i) => Math.round(v + (b[i] - v) * t));

/** Build the week as points. Density scales down on small screens. */
function buildCloud(dense: boolean) {
  const rand = seeded(20261215);
  const xs: number[] = [];
  const ys: number[] = [];
  const bs: number[] = [];
  const zs: number[] = [];
  const cls: number[] = [];
  const kinds: number[] = [];
  const add = (x: number, y: number, base: number, z: number, c: number, k: number) => {
    xs.push(x);
    ys.push(y);
    bs.push(base);
    zs.push(z);
    cls.push(c);
    kinds.push(k);
  };

  const ground = (x: number, z: number) =>
    Math.sin(x * 0.09 + z * 0.05) * 0.35 + Math.sin(z * 0.17 - x * 0.04) * 0.25 + Math.sin(x * 0.31) * 0.08;

  const span = (h: number, s: number, e: number) => smooth(s - 0.06, s + 0.06, h) * (1 - smooth(e - 0.06, e + 0.06, h));

  const STEP = dense ? 0.42 : 0.75;
  const ROW = dense ? 0.9 : 1.45;
  const zMin = hourZ(FIRST_HOUR) - 4;
  const zMax = hourZ(LAST_HOUR) + 4;
  const xMax = dayX(6) + HALF_BAND + 4;

  for (let z = zMin; z <= zMax; z += ROW) {
    for (let x = -xMax; x <= xMax; x += STEP * (0.75 + rand() * 0.5)) {
      const zz = z + (rand() - 0.5) * 0.2;
      const base = ground(x, zz);
      const d = Math.round(x / DAY_GAP + 3);
      const inWeek = d >= 0 && d <= 6;
      const band = inWeek ? 1 - smooth(HALF_BAND - 1, HALF_BAND + 0.5, Math.abs(x - dayX(d))) : 0;
      const h = zz / HOUR_DEPTH + MID_HOUR;
      let y = base;
      let c = GROUND;
      if (band > 0) {
        let block = 0;
        for (const [md, s, e] of MEETINGS) if (md === d) block = Math.max(block, span(h, s, e));
        let free = 0;
        for (const [fd, s, e] of FOUND) if (fd === d) free = Math.max(free, span(h, s, e));
        let cone = 0;
        for (const [rd, rh] of REMINDERS) {
          if (rd !== d) continue;
          const dist = Math.hypot(x - dayX(d), (h - rh) * HOUR_DEPTH);
          cone = Math.max(cone, 1 - dist / 2.2);
        }
        if (block * band > 0.02) {
          y = base + BLOCK * block * band;
          if (block * band > 0.5) c = MEETING;
        } else if (cone > 0) {
          y = base + 2.4 * cone;
          if (cone > 0.25) c = REMINDER;
        } else if (free * band > 0.5) {
          y = base - 0.5;
          c = FREE;
        }
      }
      add(x, y, base, zz, c, SURFACE);
    }
  }

  // The sides of each meeting block, so they read as structures.
  const wallStep = dense ? 0.7 : 1.2;
  const wallRise = dense ? 0.5 : 0.85;
  for (const [d, s, e] of MEETINGS) {
    const x0 = dayX(d) - HALF_BAND + 0.8;
    const x1 = dayX(d) + HALF_BAND - 0.8;
    const z0 = hourZ(s);
    const z1 = hourZ(e);
    const edge: [number, number][] = [];
    for (let x = x0; x <= x1; x += wallStep) edge.push([x, z0], [x, z1]);
    for (let z = z0; z <= z1; z += wallStep) edge.push([x0, z], [x1, z]);
    for (const [x, z] of edge) {
      const base = ground(x, z);
      for (let y = 0.4; y < BLOCK; y += wallRise) add(x, base + y + rand() * 0.1, base, z, MEETING, WALL);
    }
  }

  // Tasks due: a thin tower at the hour, with a small cap.
  for (const [d, h] of TASKS) {
    const x = dayX(d) + 3;
    const z = hourZ(h);
    const base = ground(x, z);
    for (let y = 0.2; y < TOWER_TOP; y += dense ? 0.12 : 0.2) {
      add(x + (rand() - 0.5) * 0.35, base + y, base, z + (rand() - 0.5) * 0.35, TASK, TOWER);
    }
    for (let i = 0; i < (dense ? 60 : 30); i++) {
      const a = rand() * Math.PI * 2;
      const r = 0.6 + rand() * 0.6;
      add(x + Math.cos(a) * r, base + TOWER_TOP + rand() * 0.4, base, z + Math.sin(a) * r, TASK, TOWER);
    }
  }

  return {
    n: xs.length,
    x: Float32Array.from(xs),
    y: Float32Array.from(ys),
    base: Float32Array.from(bs),
    z: Float32Array.from(zs),
    cls: Uint8Array.from(cls),
    kind: Uint8Array.from(kinds),
  };
}

export function WeekCloud({
  className,
  layers = ALL_ON,
  callouts = [],
  centerX = 0.5,
  centerY = 0.55,
  zoom = 1,
  yaw = -0.5,
  pitch = 0.62,
}: {
  className?: string;
  layers?: Layers;
  callouts?: Callout[];
  centerX?: number;
  centerY?: number;
  zoom?: number;
  yaw?: number;
  /** How far the view looks down, in radians. */
  pitch?: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const calloutEls = useRef<(HTMLDivElement | null)[]>([]);
  const layersRef = useRef(layers);
  const calloutsRef = useRef(callouts);
  useLayoutEffect(() => {
    layersRef.current = layers;
    calloutsRef.current = callouts;
  });

  useEffect(() => {
    const el = box.current;
    const cv = canvas.current;
    const ctx = cv?.getContext("2d");
    if (!el || !cv || !ctx) return;

    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    // Colours per bucket: shade by alpha, then lime by alpha, packed as RGBA pixels. Read from the
    // theme's tokens, and read again when the theme changes (next-themes swaps the class on <html>).
    const littleEndian = new Uint8Array(new Uint32Array([1]).buffer)[0] === 1;
    const pack = ([r, g, b]: number[], a: number) => {
      const A = Math.round(a * 255);
      return littleEndian ? ((A << 24) | (b << 16) | (g << 8) | r) >>> 0 : ((r << 24) | (g << 16) | (b << 8) | A) >>> 0;
    };
    let colors = new Uint32Array(0);
    // Dark dots on paper read thinner than light dots on night, so by day they're drawn larger.
    let dotScale = 1;
    const readStyles = () => {
      const lo = tokenRgb(el, "--point-lo", [70, 88, 110]);
      const mid = tokenRgb(el, "--point-mid", [150, 168, 182]);
      const hi = tokenRgb(el, "--point-hi", [236, 244, 250]);
      const lime = tokenRgb(el, "--brand", [200, 240, 90]);
      const day = hi[0] + hi[1] + hi[2] < lo[0] + lo[1] + lo[2];
      dotScale = day ? 1.4 : 1;
      const alphaOf = day ? [0.62, 0.78, 0.9, 1] : [0.42, 0.62, 0.82, 1];
      const ramp = Array.from({ length: SHADES }, (_, i) => {
        const t = i / (SHADES - 1);
        return t < 0.5 ? mix(lo, mid, t * 2) : mix(mid, hi, (t - 0.5) * 2);
      });
      const next: number[] = [];
      for (let s = 0; s < SHADES; s++) for (let a = 0; a < ALPHAS; a++) next.push(pack(ramp[s], alphaOf[a]));
      for (let a = 0; a < ALPHAS; a++) next.push(pack(lime, alphaOf[a]));
      colors = Uint32Array.from(next);
    };
    readStyles();
    const LIME_BUCKET = SHADES * ALPHAS;
    const BUCKETS = LIME_BUCKET + ALPHAS;

    let cloud = buildCloud(innerWidth >= 700);
    // Per frame: each visible point's screen position, size and fill bucket, then a counting sort
    // by bucket so each fill style is set once.
    let sx = new Float32Array(0);
    let sy = new Float32Array(0);
    let sr = new Float32Array(0);
    let bk = new Uint8Array(0);
    let order = new Int32Array(0);
    const counts = new Int32Array(BUCKETS + 1);
    const allocBuckets = () => {
      sx = new Float32Array(cloud.n);
      sy = new Float32Array(cloud.n);
      sr = new Float32Array(cloud.n);
      bk = new Uint8Array(cloud.n);
      order = new Int32Array(cloud.n);
    };
    allocBuckets();

    let W = 0;
    let H = 0;
    let raf = 0;
    let visible = true;
    let last = 0;
    let clock = 0; // ms of animation time, advanced only while playing
    // How far the first sweep has scanned; free time behind it is found (lime) and stays found.
    let scanned = -Infinity;
    let tiltX = 0;
    let tiltY = 0;
    let aimX = 0;
    let aimY = 0;
    // Layer levels ease between 0 and 1 rather than jump.
    const level = { calendar: 1, tasks: 1, reminders: 1, found: 1 };

    // Points are written straight into a pixel buffer and handed to the canvas once a frame: about a
    // hundred thousand fillRect calls a frame kept the main thread busy and made the page sluggish.
    let img: ImageData | null = null;
    let pixels = new Uint32Array(0);
    let scale = 1;
    const resize = () => {
      const r = el.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = Math.max(1, r.width);
      H = Math.max(1, r.height);
      cv.width = Math.round(W * dpr);
      cv.height = Math.round(H * dpr);
      scale = dpr;
      img = ctx.createImageData(cv.width, cv.height);
      pixels = new Uint32Array(img.data.buffer);
      const dense = innerWidth >= 700;
      if ((cloud.n > 30000) !== dense) {
        cloud = buildCloud(dense);
        allocBuckets();
      }
    };

    const sweepAt = (t: number) => {
      const cycle = SWEEP_MS + SWEEP_HOLD_MS;
      const k = t % cycle;
      if (k >= SWEEP_MS) return null;
      return SWEEP_FROM + (SWEEP_TO - SWEEP_FROM) * easeInOut(k / SWEEP_MS);
    };

    const draw = (still: boolean) => {
      const L = layersRef.current;
      const ease = still ? 1 : 0.12;
      for (const key of ["calendar", "tasks", "reminders", "found"] as const) {
        level[key] += ((L[key] ? 1 : 0) - level[key]) * ease;
        if (Math.abs(level[key] - (L[key] ? 1 : 0)) < 0.002) level[key] = L[key] ? 1 : 0;
      }

      const theta = yaw + (still ? 0 : (clock / 1000 / REVOLUTION_S) * Math.PI * 2) + tiltX;
      const phi = pitch + tiltY;
      const cosT = Math.cos(theta);
      const sinT = Math.sin(theta);
      const cosP = Math.cos(phi);
      const sinP = Math.sin(phi);
      const dist = 175;
      // Narrow boxes (phones) get a closer view, so the week still fills them.
      const focal = Math.min(W, H * 1.35) * 1.18 * zoom * (W < 600 ? 1.45 : 1);
      const cx = W * centerX;
      const cy = H * centerY;
      const sweep = still ? 12 : sweepAt(clock);
      if (sweep !== null) scanned = Math.max(scanned, sweep);
      else if (clock > SWEEP_MS) scanned = Infinity;
      const lit = level.found;

      counts.fill(0);
      let shown = 0;
      const { n, x, y, base, z, cls, kind } = cloud;
      for (let i = 0; i < n; i++) {
        const c = cls[i];
        let lv = 1;
        if (c === MEETING) lv = level.calendar;
        else if (c === TASK) lv = level.tasks;
        else if (c === REMINDER) lv = level.reminders;
        if (kind[i] !== SURFACE && lv <= 0.01) continue;
        const yy = (base[i] + (y[i] - base[i]) * lv) * LIFT - 3;
        const px = x[i];
        const pz = z[i];
        const x1 = px * cosT - pz * sinT;
        const z1 = px * sinT + pz * cosT;
        const y2 = yy * cosP - z1 * sinP;
        const z2 = yy * sinP + z1 * cosP;
        const depth = dist + z2;
        if (depth < 20) continue;
        const s = focal / depth;
        const qx = cx + x1 * s;
        const qy = cy - y2 * s;
        if (qx < -4 || qx > W + 4 || qy < -4 || qy > H + 4) continue;

        let a = Math.max(0, Math.min(ALPHAS - 1, Math.floor(((dist + 95 - depth) / 190) * ALPHAS)));
        if (kind[i] !== SURFACE && lv < 1) a = Math.min(a, Math.floor(lv * (ALPHAS - 1)));
        let bucket: number;
        if (c === FREE && lit > 0.5 && px <= scanned) {
          bucket = LIME_BUCKET + Math.max(2, a);
        } else {
          let shade = Math.max(0, Math.min(SHADES - 1, Math.floor(((yy + 5.5) / 15) * SHADES)));
          if (sweep !== null) {
            const d = Math.abs(px - sweep);
            if (d < 1.6) {
              shade = SHADES - 1;
              a = ALPHAS - 1;
            } else if (d < 6) {
              shade = Math.min(SHADES - 1, shade + Math.round(5 * (1 - (d - 1.6) / 4.4)) + 1);
              a = Math.min(ALPHAS - 1, a + 1);
            }
          }
          bucket = shade * ALPHAS + a;
        }
        sx[shown] = qx;
        sy[shown] = qy;
        sr[shown] = dotScale * Math.max(0.9, Math.min(2.3, s * 0.14)) * (c === FREE && lit > 0.5 && px <= scanned ? 1.25 : 1);
        bk[shown] = bucket;
        counts[bucket + 1]++;
        shown++;
      }

      for (let b = 1; b <= BUCKETS; b++) counts[b] += counts[b - 1];
      const start = counts.slice(0, BUCKETS);
      for (let j = 0; j < shown; j++) order[start[bk[j]]++] = j;

      if (img) {
        const PW = img.width;
        const PH = img.height;
        pixels.fill(0);
        // Dimmer buckets first, so the brighter and lime points land on top.
        for (let b = 0; b < BUCKETS; b++) {
          const from = counts[b];
          const to = counts[b + 1];
          if (from === to) continue;
          const col = colors[b];
          for (let o = from; o < to; o++) {
            const j = order[o];
            const size = Math.max(1, Math.round(sr[j] * scale));
            const x0 = Math.round(sx[j] * scale - size / 2);
            const y0 = Math.round(sy[j] * scale - size / 2);
            const xa = x0 < 0 ? 0 : x0;
            const xb = x0 + size > PW ? PW : x0 + size;
            if (xb <= xa) continue;
            const ya = y0 < 0 ? 0 : y0;
            const yb = y0 + size > PH ? PH : y0 + size;
            for (let yy = ya; yy < yb; yy++) {
              const row = yy * PW;
              for (let xx = xa; xx < xb; xx++) pixels[row + xx] = col;
            }
          }
        }
        ctx.putImageData(img, 0, 0);
      }

      // Leaders follow their points.
      calloutsRef.current.forEach((c, i) => {
        const node = calloutEls.current[i];
        if (!node) return;
        const px = dayX(c.day);
        const pz = hourZ(c.hour);
        const yy = c.lift * LIFT - 3;
        const x1 = px * cosT - pz * sinT;
        const z1 = px * sinT + pz * cosT;
        const y2 = yy * cosP - z1 * sinP;
        const z2 = yy * sinP + z1 * cosP;
        const s = focal / (dist + z2);
        const ax = cx + x1 * s;
        const ay = cy - y2 * s;
        // On a narrow box only the found callout shows; two would collide.
        const layerOn = c.found ? px <= scanned && layersRef.current.found : layersRef.current.calendar && W >= 600;
        const inside = ax > 24 && ax < W - 24 && ay > 120 && ay < H - 16;
        node.style.transform = `translate3d(${ax.toFixed(1)}px, ${ay.toFixed(1)}px, 0)`;
        node.classList.toggle("is-hidden", !(layerOn && inside));
        node.classList.toggle("is-flip", ax > W * 0.62);
      });
    };

    const frame = (now: number) => {
      raf = 0;
      const dt = last ? Math.min(now - last, 100) : 16;
      if (!last || dt >= 30) {
        last = now;
        clock += dt;
        tiltX += (aimX - tiltX) * 0.06;
        tiltY += (aimY - tiltY) * 0.06;
        draw(false);
      }
      schedule();
    };
    const playing = () => visible && !document.hidden && !reduce.matches;
    const schedule = () => {
      if (!raf && playing()) raf = requestAnimationFrame(frame);
    };
    const still = () => {
      scanned = Infinity;
      draw(true);
    };

    resize();
    if (reduce.matches) still();
    else draw(false);
    cv.classList.add("is-live");
    schedule();

    const ro = new ResizeObserver(() => {
      resize();
      if (playing()) draw(false);
      else still();
    });
    ro.observe(el);
    const io = new IntersectionObserver((entries) => {
      visible = entries[0]?.isIntersecting ?? true;
      last = 0;
      schedule();
    });
    io.observe(el);
    const onVisibility = () => {
      last = 0;
      schedule();
    };
    document.addEventListener("visibilitychange", onVisibility);
    const onReduce = () => {
      if (reduce.matches) {
        cancelAnimationFrame(raf);
        raf = 0;
        still();
      } else {
        last = 0;
        schedule();
      }
    };
    reduce.addEventListener("change", onReduce);
    // The pointer tilts the view a few degrees.
    const onPointer = (e: PointerEvent) => {
      if (e.pointerType !== "mouse") return;
      const r = el.getBoundingClientRect();
      aimX = ((e.clientX - r.left) / r.width - 0.5) * 0.16;
      aimY = ((e.clientY - r.top) / r.height - 0.5) * 0.08;
    };
    const onLeave = () => {
      aimX = 0;
      aimY = 0;
    };
    el.addEventListener("pointermove", onPointer);
    el.addEventListener("pointerleave", onLeave);
    // Layer switches change the picture even when it isn't playing.
    const redrawStill = () => {
      if (!playing()) draw(true);
    };
    el.addEventListener("cloud:layers", redrawStill);
    // A theme switch changes the point colours.
    const themeWatch = new MutationObserver(() => {
      readStyles();
      redrawStill();
    });
    themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      themeWatch.disconnect();
      io.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      reduce.removeEventListener("change", onReduce);
      el.removeEventListener("pointermove", onPointer);
      el.removeEventListener("pointerleave", onLeave);
      el.removeEventListener("cloud:layers", redrawStill);
    };
  }, [centerX, centerY, zoom, yaw, pitch]);

  // When a layer switch changes while still, redraw once.
  useEffect(() => {
    box.current?.dispatchEvent(new Event("cloud:layers"));
  }, [layers]);

  return (
    <div ref={box} aria-hidden className={cn("cloud", className)}>
      <canvas ref={canvas} className="cloud__canvas" />
      {callouts.map((c, i) => (
        <div
          key={c.label}
          ref={(node) => {
            calloutEls.current[i] = node;
          }}
          className={cn("callout is-hidden", c.found && "callout--found")}
        >
          <span className="callout__dot" />
          <span className="callout__leader" />
          <span className="callout__note">
            <span>{c.label}</span>
            <b className="num">
              {c.value}
              <span className="u">&thinsp;{c.unit}</span>
            </b>
          </span>
        </div>
      ))}
    </div>
  );
}


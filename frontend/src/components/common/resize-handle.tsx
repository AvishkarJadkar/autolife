"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

const MIN = 360;
const STEP = 32;

function maxWidth() {
  return typeof window === "undefined" ? 1600 : Math.max(MIN, Math.floor(window.innerWidth * 0.92));
}

function clamp(w: number) {
  return Math.min(Math.max(Math.round(w), MIN), maxWidth());
}

/** Width of a right-side panel that the user can drag, remembered per `storageKey`. */
export function usePanelWidth(storageKey: string, initial: number) {
  const [width, setWidth] = useState(initial);

  useEffect(() => {
    const saved = Number(window.localStorage.getItem(storageKey));
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once after hydration
    if (saved) setWidth(clamp(saved));
  }, [storageKey]);

  useEffect(() => {
    const onResize = () => setWidth((w) => clamp(w));
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const update = useCallback(
    (w: number, persist: boolean) => {
      const next = clamp(w);
      setWidth(next);
      if (persist) window.localStorage.setItem(storageKey, String(next));
    },
    [storageKey],
  );

  return { width, setWidth: update, reset: () => update(initial, true) };
}

/**
 * Drag handle on the left edge of a right-side panel. Drag to resize, arrow keys for keyboard
 * users, double-click to reset.
 */
export function ResizeHandle({
  width,
  onResize,
  onReset,
  label = "Resize panel",
}: {
  width: number;
  onResize: (width: number, persist: boolean) => void;
  onReset: () => void;
  label?: string;
}) {
  const drag = useRef<{ startX: number; startW: number } | null>(null);
  const [active, setActive] = useState(false);

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={width}
      aria-valuemin={MIN}
      tabIndex={0}
      title="Drag to resize · double-click to reset"
      onPointerDown={(e) => {
        e.preventDefault();
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { startX: e.clientX, startW: width };
        setActive(true);
      }}
      onPointerMove={(e) => {
        if (!drag.current) return;
        // The panel is anchored right, so dragging left makes it wider.
        onResize(drag.current.startW + (drag.current.startX - e.clientX), false);
      }}
      onPointerUp={(e) => {
        if (!drag.current) return;
        onResize(drag.current.startW + (drag.current.startX - e.clientX), true);
        drag.current = null;
        setActive(false);
      }}
      onPointerCancel={() => {
        drag.current = null;
        setActive(false);
      }}
      onDoubleClick={onReset}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft") onResize(width + STEP, true);
        else if (e.key === "ArrowRight") onResize(width - STEP, true);
        else return;
        e.preventDefault();
      }}
      className={cn(
        "group absolute inset-y-0 -left-1.5 z-10 hidden w-3 cursor-col-resize touch-none outline-none sm:block",
      )}
    >
      <span
        className={cn(
          "bg-border absolute inset-y-0 left-1/2 w-px -translate-x-1/2 transition-colors",
          "group-hover:bg-foreground/30 group-focus-visible:bg-ring",
          active && "bg-foreground/40",
        )}
      />
      <span
        className={cn(
          "bg-muted-foreground/40 absolute top-1/2 left-1/2 h-8 w-1 -translate-1/2 rounded-full opacity-0 transition-opacity",
          "group-hover:opacity-100 group-focus-visible:opacity-100",
          active && "opacity-100",
        )}
      />
    </div>
  );
}

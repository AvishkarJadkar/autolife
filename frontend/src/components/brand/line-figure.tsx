"use client";

import { Basket, Drawer, Plot, Settle } from "@lucasmarkes/hairline/react";
import { cn } from "@/lib/utils";

/**
 * Isometric line figures from Hairline (https://github.com/lucasmarkes/hairline), themed with
 * the app's own tokens so they sit on paper rather than on a plate of their own.
 * Each figure answers the pointer and rests under prefers-reduced-motion.
 */
const FIGURES = {
  /** Crooked tiles that settle into a tree: things finding their place. */
  settle: Settle,
  /** A drawer that opens on nothing: an empty list. */
  drawer: Drawer,
  /** A basket with a bare floor: nothing collected yet. */
  basket: Basket,
  /** A chart whose bars are flat at zero: no history yet. */
  plot: Plot,
} as const;

export type LineFigureName = keyof typeof FIGURES;

export function LineFigure({
  name,
  label,
  intensity = 0.5,
  play = false,
  plate = "var(--background)",
  className,
}: {
  name: LineFigureName;
  label: string;
  intensity?: number;
  play?: boolean;
  /** The colour the figure sits on. Plates are filled, so this must match the surface behind it. */
  plate?: string;
  className?: string;
}) {
  const Figure = FIGURES[name];
  return (
    <Figure
      label={label}
      intensity={intensity}
      play={play}
      className={cn("text-foreground", className)}
      style={
        {
          "--hairline-plate": plate,
          "--hairline-hi": "var(--foreground)",
          "--hairline-edge": "color-mix(in oklch, var(--foreground) 62%, var(--background))",
          "--hairline-mid": "color-mix(in oklch, var(--foreground) 38%, var(--background))",
          "--hairline-lo": "color-mix(in oklch, var(--foreground) 16%, var(--background))",
          "--hairline-stroke": "0.9",
        } as React.CSSProperties
      }
    />
  );
}

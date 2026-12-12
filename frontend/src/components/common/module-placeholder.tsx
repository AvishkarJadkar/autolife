import { notFound } from "next/navigation";
import { ALL_NAV } from "@/components/shell/nav";
import { Page } from "./page";

/** Honest "not built yet" state for modules that are on the roadmap. No fake controls. */
export function ModulePlaceholder({ href, points }: { href: string; points: string[] }) {
  const item = ALL_NAV.find((n) => n.href === href);
  if (!item) notFound();
  const Icon = item.icon;
  return (
    <Page>
      <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
        <div className="bg-background mb-5 flex size-12 items-center justify-center rounded-2xl border shadow-xs">
          <Icon className="size-5" />
        </div>
        <h1 className="text-xl font-semibold">{item.label}</h1>
        <p className="text-muted-foreground mt-1.5 max-w-sm text-sm">{item.description}.</p>
        <p className="text-muted-foreground/80 mt-6 text-xs font-medium tracking-wide uppercase">Not available yet</p>
        <ul className="text-muted-foreground mt-3 grid gap-1.5 text-sm">
          {points.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      </div>
    </Page>
  );
}

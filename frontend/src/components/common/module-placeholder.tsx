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
        <div className="text-brand ring-hairline mb-5 flex size-12 items-center justify-center rounded-full ring-1">
          <Icon className="size-5" />
        </div>
        <h1 className="font-display text-3xl">{item.label}</h1>
        <p className="text-muted-foreground mt-1.5 max-w-sm text-sm">{item.description}.</p>
        <p className="text-muted-foreground mt-6 text-sm">Not available yet</p>
        <ul className="text-muted-foreground mt-3 grid gap-1.5 text-sm">
          {points.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      </div>
    </Page>
  );
}

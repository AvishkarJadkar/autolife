import { cn } from "@/lib/utils";

export function Page({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-5xl px-5 py-8 md:px-10 md:py-10", className)}>{children}</div>;
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <div className="rule-b mb-8 flex flex-wrap items-end justify-between gap-4 pb-5">
      <div className="grid gap-1">
        <h1 className="font-display text-[2rem] leading-tight">{title}</h1>
        {description && <p className="text-muted-foreground text-sm">{description}</p>}
      </div>
      {actions}
    </div>
  );
}

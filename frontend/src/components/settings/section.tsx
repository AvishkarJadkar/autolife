import { cn } from "@/lib/utils";

export function SettingsCard({
  title,
  description,
  children,
  footer,
  className,
}: {
  title: string;
  description?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("bg-card ring-hairline overflow-hidden rounded-xl ring-1", className)}>
      <div className="grid gap-1 px-5 pt-5">
        <h2 className="font-display text-xl">{title}</h2>
        {description && <p className="text-muted-foreground text-sm">{description}</p>}
      </div>
      <div className="grid gap-5 p-5">{children}</div>
      {footer && <div className="bg-muted/30 border-hairline flex items-center justify-end gap-2 border-t px-5 py-3">{footer}</div>}
    </section>
  );
}

export function SettingRow({
  title,
  description,
  control,
  htmlFor,
}: {
  title: string;
  description?: string;
  control: React.ReactNode;
  htmlFor?: string;
}) {
  return (
    <div className="flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
      <label htmlFor={htmlFor} className="grid gap-0.5">
        <span className="text-sm font-medium">{title}</span>
        {description && <span className="text-muted-foreground text-xs">{description}</span>}
      </label>
      {control}
    </div>
  );
}

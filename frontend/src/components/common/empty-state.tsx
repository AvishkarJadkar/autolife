import type { LucideIcon } from "lucide-react";
import { LineFigure, type LineFigureName } from "@/components/brand/line-figure";
import { cn } from "@/lib/utils";

export function EmptyState({
  icon: Icon,
  figure,
  title,
  description,
  action,
  className,
}: {
  icon: LucideIcon;
  /** A Hairline line figure, for the first-run empty state of a whole module. Takes the icon's place. */
  figure?: LineFigureName;
  title: string;
  description?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center px-6 py-16 text-center", className)}>
      {figure ? (
        <LineFigure name={figure} label={title} plate="var(--canvas)" className="mb-2 w-44" />
      ) : (
        <div className="text-muted-foreground mb-4 flex size-10 items-center justify-center rounded-full border">
          <Icon className="size-4.5" />
        </div>
      )}
      <p className="font-display text-xl">{title}</p>
      {description && <p className="text-muted-foreground mt-1 max-w-xs text-sm">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <p className="text-sm font-medium">Something went wrong</p>
      <p className="text-muted-foreground mt-1 text-sm">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="text-foreground mt-4 text-sm font-medium underline-offset-4 hover:underline"
        >
          Try again
        </button>
      )}
    </div>
  );
}

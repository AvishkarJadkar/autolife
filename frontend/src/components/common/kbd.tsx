import { cn } from "@/lib/utils";

export function Kbd({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        "bg-muted text-foreground/75 inline-flex h-5 min-w-5 items-center justify-center rounded border px-1 font-sans text-[11px] font-medium",
        className,
      )}
    >
      {children}
    </kbd>
  );
}

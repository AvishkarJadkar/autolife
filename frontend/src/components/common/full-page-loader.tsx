"use client";

import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";

export function FullPageLoader({ error, onRetry }: { error?: unknown; onRetry?: () => void }) {
  return (
    <div className="bg-canvas flex min-h-svh items-center justify-center">
      {error ? (
        <div className="grid justify-items-center gap-3 text-center">
          <p className="text-sm font-medium">We couldn&apos;t load your workspace.</p>
          <p className="text-muted-foreground text-sm">
            {error instanceof Error ? error.message : "Unexpected error."}
          </p>
          {onRetry && (
            <Button variant="outline" size="sm" onClick={onRetry}>
              Try again
            </Button>
          )}
        </div>
      ) : (
        <Loader2 className="text-muted-foreground size-5 animate-spin" aria-label="Loading" />
      )}
    </div>
  );
}

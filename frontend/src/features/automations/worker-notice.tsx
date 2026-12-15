"use client";

import { TriangleAlert } from "lucide-react";
import { useWorkerStatus } from "./api";

/**
 * Says plainly when no background worker is running. Automations, scheduled runs and reminder
 * delivery all happen in the worker, so without it runs sit in the queue with no other sign.
 */
export function WorkerNotice({ affects }: { affects: string }) {
  const status = useWorkerStatus();
  if (!status.data || status.data.running) return null;
  return (
    <div role="status" className="bg-warning/10 ring-warning/30 mb-6 flex gap-3 rounded-lg p-4 text-sm ring-1">
      <TriangleAlert aria-hidden className="text-warning-ink mt-0.5 size-4 shrink-0" />
      <div className="grid gap-1">
        <p className="font-medium">The background worker isn&apos;t running</p>
        <p className="text-muted-foreground">
          {affects} It picks up where it left off as soon as it&apos;s back. To start it, run{" "}
          <code className="bg-muted rounded px-1 py-0.5 text-[0.8125rem]">uv run python -m app.worker</code> in the backend
          folder.
        </p>
      </div>
    </div>
  );
}

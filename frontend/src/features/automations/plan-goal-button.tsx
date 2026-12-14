"use client";

import { Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/errors";
import { useRunWorkflow, useWorkflows } from "./api";

/** Starts the Goal planning automation for one goal and opens its run. */
export function PlanGoalButton({ goalId }: { goalId: string }) {
  const router = useRouter();
  const workflows = useWorkflows();
  const run = useRunWorkflow();
  const blocked = workflows.data?.find((w) => w.kind === "goal_planning")?.blocked_reason ?? null;

  async function start() {
    try {
      const r = await run.mutateAsync({ kind: "goal_planning", goalId });
      router.push(`/automations?run=${r.id}`);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <div className="grid gap-1.5">
      <Button type="button" variant="outline" size="sm" className="justify-self-start" onClick={start} disabled={run.isPending || !!blocked}>
        <Sparkles /> {run.isPending ? "Starting…" : "Plan with AI"}
      </Button>
      <p className="text-muted-foreground text-xs">
        {blocked ?? "Drafts milestones, tasks and weekly focus time. Nothing is added until you approve it."}
      </p>
    </div>
  );
}

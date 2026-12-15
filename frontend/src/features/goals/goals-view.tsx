"use client";

import { Plus, Target } from "lucide-react";
import { useState } from "react";
import { EmptyState, ErrorState } from "@/components/common/empty-state";
import { Page, PageHeader } from "@/components/common/page";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { Goal } from "@/types";
import { useGoals } from "./api";
import { GoalCard, GoalDetail, NewGoalDialogBody } from "./goals";
import { HabitsSection } from "./habits";

type Status = "active" | "completed" | "archived";

export function GoalsView() {
  const [status, setStatus] = useState<Status>("active");
  const goals = useGoals(status);
  const active = useGoals("active");
  const [sheet, setSheet] = useState<{ mode: "new" } | { mode: "detail"; id: string } | null>(null);
  // Just-created goal, shown until the refetched list includes it.
  const [created, setCreated] = useState<Goal | null>(null);
  const detail =
    sheet?.mode === "detail"
      ? (goals.data?.find((g) => g.id === sheet.id) ?? (created?.id === sheet.id ? created : undefined))
      : undefined;

  return (
    <Page>
      <PageHeader
        title="Goals & Habits"
        actions={
          <Button onClick={() => setSheet({ mode: "new" })}>
            <Plus /> New goal
          </Button>
        }
      />

      <div className="grid gap-10">
        <HabitsSection goals={active.data ?? []} />

        <section aria-labelledby="goals-heading">
          <div className="mb-3 flex items-center justify-between">
            <h2 id="goals-heading" className="text-sm font-medium">
              Goals
            </h2>
            <div className="flex gap-1 text-xs" role="tablist" aria-label="Goal status">
              {(["active", "completed", "archived"] as const).map((s) => (
                <button
                  key={s}
                  type="button"
                  role="tab"
                  aria-selected={status === s}
                  onClick={() => setStatus(s)}
                  className={cn(
                    "rounded-md px-2 py-1 capitalize transition-colors",
                    status === s ? "bg-muted text-foreground font-medium" : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {s === "completed" ? "Achieved" : s}
                </button>
              ))}
            </div>
          </div>
          {goals.isPending ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <Skeleton className="h-28 rounded-xl" />
              <Skeleton className="h-28 rounded-xl" />
            </div>
          ) : goals.isError ? (
            <ErrorState message={errorMessage(goals.error)} onRetry={() => goals.refetch()} />
          ) : goals.data.length === 0 ? (
            <EmptyState
              icon={Target}
              figure={status === "active" ? "plot" : undefined}
              title={status === "active" ? "No active goals" : status === "completed" ? "No achieved goals yet" : "Nothing archived"}
              description={status === "active" ? "Set a goal, break it into milestones, and track progress as you finish tasks." : undefined}
              action={
                status === "active" && (
                  <Button variant="outline" onClick={() => setSheet({ mode: "new" })}>
                    <Plus /> New goal
                  </Button>
                )
              }
              className="rounded-xl"
            />
          ) : (
            <div className="stagger grid gap-3 sm:grid-cols-2">
              {goals.data.map((g) => (
                <GoalCard key={g.id} goal={g} onOpen={() => setSheet({ mode: "detail", id: g.id })} />
              ))}
            </div>
          )}
        </section>
      </div>

      <Sheet open={sheet !== null && (sheet.mode === "new" || !!detail)} onOpenChange={(o) => !o && setSheet(null)}>
        <SheetContent className="w-full gap-0 sm:max-w-md">
          {sheet?.mode === "new" && (
            <NewGoalDialogBody onClose={() => setSheet(null)} onCreated={(g) => {
                setCreated(g);
                setStatus("active");
                setSheet({ mode: "detail", id: g.id });
              }} />
          )}
          {detail && <GoalDetail key={detail.id} goal={detail} onClose={() => setSheet(null)} />}
        </SheetContent>
      </Sheet>
    </Page>
  );
}

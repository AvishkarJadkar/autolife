"use client";

import { Check, CircleAlert, Clock, ExternalLink, ShieldCheck, X } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { Approval } from "@/types";
import { useDecideApproval } from "./api";

type Field = { label: string; value: string };
type GoalPlanMilestone = {
  title: string;
  due_date: string | null;
  tasks: { title: string; due_date: string | null; priority: string }[];
};
type PlanBlock = { title: string; start: string; end: string; task?: string | null; note?: string | null };

const STATUS: Record<string, { label: string; icon: typeof Check; tone: string }> = {
  executed: { label: "Approved and done", icon: Check, tone: "text-success" },
  failed: { label: "Approved, but it failed", icon: CircleAlert, tone: "text-destructive" },
  rejected: { label: "Declined. Nothing changed", icon: X, tone: "text-muted-foreground" },
  expired: { label: "Expired. Nothing changed", icon: Clock, tone: "text-muted-foreground" },
};

export function ApprovalCard({ approval }: { approval: Approval }) {
  const decide = useDecideApproval();
  const fields = (approval.preview.fields ?? []) as Field[];
  const plan = approval.preview.plan as { blocks: PlanBlock[] } | undefined;
  const email = approval.preview.email as { body: string } | undefined;
  const goalPlan = approval.preview.goal_plan as GoalPlanMilestone[] | undefined;
  const pending = approval.status === "pending";
  const done = STATUS[approval.status];
  const link = (approval.result?.link as string | undefined) ?? undefined;

  async function act(decision: "approve" | "reject") {
    try {
      const res = await decide.mutateAsync({ id: approval.id, decision });
      if (res.status === "executed") toast.success((res.result?.summary as string) ?? "Done");
      else if (res.status === "failed") toast.error(res.error ?? "The action failed");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <div
      className={cn(
        "bg-card ring-hairline relative grid gap-3 overflow-hidden rounded-2xl p-4 pl-5 text-sm ring-1",
        pending && "ring-warning/45 before:bg-warning before:absolute before:inset-y-0 before:left-0 before:w-[3px]",
      )}
    >
      <div className="flex items-start gap-2.5">
        <ShieldCheck className={cn("mt-0.5 size-4 shrink-0", pending ? "text-warning-ink" : "text-muted-foreground")} />
        <div className="grid gap-0.5">
          <p className="font-medium">{approval.title}</p>
          {pending && <p className="text-muted-foreground text-xs">{approval.reason}</p>}
        </div>
      </div>

      {fields.length > 0 && (
        <dl className="grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-1.5 pl-6.5">
          {fields.map((f) => (
            <div key={f.label} className="contents">
              <dt className="text-muted-foreground">{f.label}</dt>
              <dd className="break-words whitespace-pre-line">{f.value}</dd>
            </div>
          ))}
        </dl>
      )}

      {email && (
        <div className="ml-6.5 grid gap-1">
          <span className="text-muted-foreground text-xs">Message (sent exactly as shown)</span>
          <div className="bg-muted/60 max-h-72 overflow-y-auto rounded-lg px-3.5 py-3 text-sm leading-relaxed break-words whitespace-pre-wrap">
            {email.body}
          </div>
        </div>
      )}

      {goalPlan && (
        <ol className="rule-t ml-6.5 grid">
          {goalPlan.map((m, i) => (
            <li key={i} className="rule-b grid gap-1.5 py-2.5">
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-medium">{m.title}</span>
                {m.due_date && (
                  <span className="text-muted-foreground shrink-0 text-xs tabular-nums">by {shortDate(m.due_date)}</span>
                )}
              </div>
              {m.tasks.length > 0 && (
                <ul className="grid gap-1">
                  {m.tasks.map((t, j) => (
                    <li key={j} className="text-muted-foreground flex items-baseline justify-between gap-3 text-xs">
                      <span className="border-hairline flex items-baseline gap-1.5 border-l pl-2.5">
                        <span className="text-foreground/90">{t.title}</span>
                        {(t.priority === "high" || t.priority === "critical") && (
                          <span className="text-warning-ink">{t.priority}</span>
                        )}
                      </span>
                      {t.due_date && <span className="shrink-0 tabular-nums">{shortDate(t.due_date)}</span>}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      )}

      {plan && (
        <ol className="rule-t ml-6.5 grid">
          {plan.blocks.map((b, i) => (
            <li key={i} className="rule-b grid grid-cols-[6.5rem_1fr] gap-3 py-2">
              <span className="text-muted-foreground text-xs leading-5 tabular-nums">
                {b.start} to {b.end}
              </span>
              <span className="grid gap-0.5">
                <span className="font-medium">{b.title}</span>
                {(b.task || b.note) && (
                  <span className="text-muted-foreground text-xs">
                    {[b.task && `Task: ${b.task}`, b.note].filter(Boolean).join(". ")}
                  </span>
                )}
              </span>
            </li>
          ))}
        </ol>
      )}

      {pending ? (
        <div className="flex gap-2 pl-6.5">
          <Button size="sm" onClick={() => act("approve")} disabled={decide.isPending}>
            <Check /> Approve
          </Button>
          <Button size="sm" variant="outline" onClick={() => act("reject")} disabled={decide.isPending}>
            Decline
          </Button>
        </div>
      ) : done ? (
        <div className={cn("flex flex-wrap items-center gap-1.5 pl-6.5 text-xs", done.tone)}>
          <done.icon className="size-3.5" />
          <span>{approval.status === "failed" && approval.error ? `${done.label}: ${approval.error}` : done.label}</span>
          {link && approval.status === "executed" && (
            <Link href={link} className="text-foreground ml-1 inline-flex items-center gap-1 underline-offset-4 hover:underline">
              View <ExternalLink className="size-3" />
            </Link>
          )}
        </div>
      ) : null}
    </div>
  );
}

/** "14 Mar" for a YYYY-MM-DD date (no timezone shift: it's a calendar date). */
function shortDate(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString(undefined, { day: "numeric", month: "short", timeZone: "UTC" });
}

"use client";

import { useState } from "react";
import { SettingsCard } from "@/components/settings/section";
import { useCurrentUser } from "@/components/shell/user-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useActivity } from "@/features/permissions/api";
import { ACTOR_LABELS, describeActivity, isWarning } from "@/lib/activity";
import { dateToZoned, formatInstant, relativeDay, todayIn } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { ActivityCategory, ActivityItem } from "@/types";

const CATEGORIES: { value: ActivityCategory | "all"; label: string }[] = [
  { value: "all", label: "Everything" },
  { value: "tasks", label: "Tasks" },
  { value: "reminders", label: "Reminders" },
  { value: "calendar", label: "Calendar" },
  { value: "journal", label: "Journal" },
  { value: "goals", label: "Goals & habits" },
  { value: "memory", label: "Memory" },
  { value: "email", label: "Email" },
  { value: "approvals", label: "Approvals" },
  { value: "automations", label: "Automations" },
  { value: "assistant", label: "Assistant & AI" },
  { value: "security", label: "Sign-ins & connections" },
  { value: "settings", label: "Settings & permissions" },
];

type Actor = "all" | "user" | "assistant" | "system";

export function ActivitySection() {
  const [category, setCategory] = useState<ActivityCategory | "all">("all");
  const [actor, setActor] = useState<Actor>("all");
  const activity = useActivity(category, actor);
  const items = activity.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <SettingsCard
      title="Activity log"
      description="Everything you, your assistant and Autolife itself have done in your account."
    >
      <div className="flex flex-wrap gap-2">
        <Select value={category} onValueChange={(v) => setCategory(v as ActivityCategory | "all")}>
          <SelectTrigger className="w-52" aria-label="Filter by area">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {CATEGORIES.map((c) => (
              <SelectItem key={c.value} value={c.value}>
                {c.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={actor} onValueChange={(v) => setActor(v as Actor)}>
          <SelectTrigger className="w-40" aria-label="Filter by who did it">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Anyone</SelectItem>
            <SelectItem value="user">You</SelectItem>
            <SelectItem value="assistant">Assistant</SelectItem>
            <SelectItem value="system">Autolife</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {activity.isPending ? (
        <div className="grid gap-2">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-6" />
          ))}
        </div>
      ) : activity.isError ? (
        <div className="flex items-center justify-between gap-4">
          <p className="text-muted-foreground text-sm">{errorMessage(activity.error, "Couldn't load activity.")}</p>
          <Button variant="outline" size="sm" onClick={() => activity.refetch()}>
            Try again
          </Button>
        </div>
      ) : items.length === 0 ? (
        <p className="text-muted-foreground py-6 text-center text-sm">
          {category === "all" && actor === "all" ? "No activity yet." : "Nothing matches these filters."}
        </p>
      ) : (
        <>
          <ActivityList items={items} />
          {activity.hasNextPage && (
            <div className="flex justify-center">
              <Button
                variant="ghost"
                size="sm"
                disabled={activity.isFetchingNextPage}
                onClick={() => activity.fetchNextPage()}
              >
                {activity.isFetchingNextPage ? "Loading…" : "Show older"}
              </Button>
            </div>
          )}
        </>
      )}
    </SettingsCard>
  );
}

function ActivityList({ items }: { items: ActivityItem[] }) {
  const user = useCurrentUser();
  const tz = user.profile.timezone;
  const today = todayIn(tz);
  const days: { day: string; items: ActivityItem[] }[] = [];
  for (const item of items) {
    const { day } = dateToZoned(item.created_at, tz);
    const last = days[days.length - 1];
    if (last?.day === day) last.items.push(item);
    else days.push({ day, items: [item] });
  }

  return (
    <div className="grid gap-5">
      {days.map(({ day, items: dayItems }) => (
        <section key={day} className="grid gap-1.5">
          <h3 className="text-muted-foreground text-xs font-medium">
            {relativeDay(day, today)}
          </h3>
          <ul className="grid gap-1.5">
            {dayItems.map((a) => (
              <li key={a.id} className="flex items-baseline justify-between gap-4 text-sm">
                <span className={cn("min-w-0 truncate", isWarning(a.action) && "text-destructive")}>
                  {describeActivity(a)}
                </span>
                <span className="text-muted-foreground flex shrink-0 items-center gap-2 text-xs tabular-nums">
                  {a.actor !== "user" && (
                    <Badge variant="secondary" className="text-[10px] font-normal">
                      {ACTOR_LABELS[a.actor] ?? a.actor}
                    </Badge>
                  )}
                  {a.ip_address && <span className="hidden sm:inline">{a.ip_address}</span>}
                  {formatInstant(a.created_at, tz, user.preferences.time_format)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

"use client";

import { AlarmClock } from "lucide-react";
import { toast } from "sonner";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { addDays, todayIn, zonedToDate } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { useSnoozeReminder } from "./api";

export function SnoozeMenu({ reminderId, size = "icon-sm" }: { reminderId: string; size?: "icon-sm" | "sm" }) {
  const user = useCurrentUser();
  const snooze = useSnoozeReminder();
  const tz = user.profile.timezone;
  const morning = (user.profile.work_start ?? "09:00").slice(0, 5);

  const run = (body: { minutes?: number; until?: string }, label: string) =>
    snooze.mutate(
      { id: reminderId, ...body },
      {
        onSuccess: () => toast.success(`Snoozed ${label}`),
        onError: (e) => toast.error(errorMessage(e)),
      },
    );

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size={size} aria-label="Snooze" disabled={snooze.isPending}>
          <AlarmClock />
          {size === "sm" && "Snooze"}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => run({ minutes: 10 }, "for 10 minutes")}>10 minutes</DropdownMenuItem>
        <DropdownMenuItem onSelect={() => run({ minutes: 60 }, "for an hour")}>1 hour</DropdownMenuItem>
        <DropdownMenuItem onSelect={() => run({ minutes: 180 }, "for 3 hours")}>3 hours</DropdownMenuItem>
        <DropdownMenuItem
          onSelect={() =>
            run({ until: zonedToDate(addDays(todayIn(tz), 1), morning, tz).toISOString() }, "until tomorrow morning")
          }
        >
          Tomorrow morning
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

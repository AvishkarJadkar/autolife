"use client";

import { Bell, BellRing, CalendarDays, CheckCheck, CheckSquare, Workflow } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useNow } from "@/hooks/use-now";
import { relativeInstant } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { Notification } from "@/types";
import { useMarkAllNotificationsRead, useMarkNotificationRead, useNotifications } from "@/features/reminders/api";

export function NotificationBell({ align = "start", side = "bottom" }: { align?: "start" | "end"; side?: "bottom" | "right" }) {
  const [open, setOpen] = useState(false);
  const list = useNotifications();
  const unread = list.data?.unread_count ?? 0;
  const readAll = useMarkAllNotificationsRead();

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"} className="relative">
          <Bell />
          {unread > 0 && (
            <span className="bg-brand ring-sidebar absolute top-1 right-1 size-2 rounded-full ring-2" aria-hidden />
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent align={align} side={side} className="w-80 p-0">
        <div className="flex items-center justify-between border-b px-3 py-2">
          <p className="text-sm font-medium">Notifications</p>
          {unread > 0 && (
            <Button
              variant="ghost"
              size="xs"
              onClick={() => readAll.mutate(undefined, { onError: (e) => toast.error(errorMessage(e)) })}
            >
              <CheckCheck /> Mark all read
            </Button>
          )}
        </div>
        <div className="max-h-96 overflow-y-auto">
          {list.isPending ? (
            <p className="text-muted-foreground px-3 py-6 text-center text-sm">Loading…</p>
          ) : list.isError ? (
            <p className="text-destructive px-3 py-6 text-center text-sm">{errorMessage(list.error)}</p>
          ) : list.data.items.length === 0 ? (
            <p className="text-muted-foreground px-3 py-8 text-center text-sm">
              You&apos;re all caught up. Reminders show up here when they go off.
            </p>
          ) : (
            list.data.items.map((n) => <Item key={n.id} n={n} onDone={() => setOpen(false)} />)
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}

function Item({ n, onDone }: { n: Notification; onDone: () => void }) {
  const user = useCurrentUser();
  const now = useNow();
  const router = useRouter();
  const read = useMarkNotificationRead();
  const Icon =
    n.type === "event" ? CalendarDays : n.type === "automation" ? Workflow : n.link?.startsWith("/tasks") ? CheckSquare : BellRing;
  return (
    <button
      type="button"
      onClick={() => {
        if (!n.read_at) read.mutate(n.id);
        if (n.link) {
          router.push(n.link);
          onDone();
        }
      }}
      className="hover:bg-muted/60 flex w-full gap-3 border-b px-3 py-2.5 text-left last:border-b-0"
    >
      <Icon className={cn("mt-0.5 size-4 shrink-0", n.read_at ? "text-muted-foreground" : "text-foreground")} />
      <span className="min-w-0 flex-1">
        <span className={cn("block truncate text-sm", !n.read_at && "font-medium")}>{n.title}</span>
        {n.body && <span className="text-muted-foreground block truncate text-xs">{n.body}</span>}
        <span className="text-muted-foreground block text-[11px]">
          {relativeInstant(n.created_at, user.profile.timezone, user.preferences.time_format, now)}
          {n.data?.late ? " · delivered late" : ""}
        </span>
      </span>
      {!n.read_at && <span className="bg-brand mt-1.5 size-1.5 shrink-0 rounded-full" aria-label="Unread" />}
    </button>
  );
}

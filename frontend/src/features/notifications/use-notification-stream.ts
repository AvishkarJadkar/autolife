"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { toast } from "sonner";
import type { Notification } from "@/types";

/**
 * Live delivery of notifications over Server-Sent Events. The worker creates the
 * notification server-side; this only displays it. If the stream drops, the
 * EventSource reconnects on its own and the bell keeps polling every minute.
 */
/**
 * No "Open" button while a side panel is on screen (the user is already looking at details;
 * e.g. the run panel updates live), or when the link points at the page already shown.
 */
function alreadyShowing(link: string): boolean {
  if (document.querySelector('[data-slot="sheet-content"]')) return true;
  const here = window.location.pathname + window.location.search;
  return link === here;
}

export function useNotificationStream(browserNotifications: boolean) {
  const qc = useQueryClient();
  const router = useRouter();
  const browserRef = useRef(browserNotifications);
  useEffect(() => {
    browserRef.current = browserNotifications;
  });

  useEffect(() => {
    if (typeof EventSource === "undefined") return;
    const source = new EventSource("/api/v1/notifications/stream");
    const onNotification = (e: MessageEvent<string>) => {
      let n: Notification;
      try {
        n = JSON.parse(e.data);
      } catch {
        console.warn("Ignoring malformed notification event");
        return;
      }
      qc.invalidateQueries({ queryKey: ["notifications"] });
      qc.invalidateQueries({ queryKey: ["reminders"] });
      qc.invalidateQueries({ queryKey: ["today"] });
      const go = () => n.link && router.push(n.link);
      toast(n.title, {
        description: n.body ?? undefined,
        duration: 10_000,
        action: n.link && !alreadyShowing(n.link) ? { label: "Open", onClick: go } : undefined,
      });
      if (
        browserRef.current &&
        typeof window.Notification !== "undefined" &&
        window.Notification.permission === "granted" &&
        document.visibilityState === "hidden"
      ) {
        const native = new window.Notification(n.title, { body: n.body ?? undefined, tag: n.id });
        native.onclick = () => {
          window.focus();
          go();
        };
      }
    };
    source.addEventListener("notification", onNotification as EventListener);
    return () => {
      source.removeEventListener("notification", onNotification as EventListener);
      source.close();
    };
  }, [qc, router]);
}

"use client";

import { AlertTriangle, CalendarDays, Check, ExternalLink, Loader2, Mail, RefreshCw } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { ErrorState } from "@/components/common/empty-state";
import { SettingsCard } from "@/components/settings/section";
import { useCurrentUser } from "@/components/shell/user-context";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Skeleton } from "@/components/ui/skeleton";
import { relativeInstant } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import type { GoogleFeature } from "@/types";
import { useConnectGoogle, useDisconnectGoogle, useIntegrations, useSyncGoogleCalendar } from "@/features/integrations/api";

const FEATURES: { id: GoogleFeature; label: string; icon: typeof Mail; description: string; access: string }[] = [
  {
    id: "gmail",
    label: "Gmail",
    icon: Mail,
    description: "Inbox triage, thread summaries, emails that need a reply, drafts you approve before sending.",
    access: "Read your email, mark it read or unread, and send email you approve. AutoLife never deletes mail or changes settings.",
  },
  {
    id: "calendar",
    label: "Google Calendar",
    icon: CalendarDays,
    description: "Your Google events appear in AutoLife and planning works around them. Edits sync both ways.",
    access: "View and edit events in your primary calendar.",
  },
];

export function ConnectionsSection() {
  const user = useCurrentUser();
  const integrations = useIntegrations();
  const connect = useConnectGoogle();
  const disconnect = useDisconnectGoogle();
  const sync = useSyncGoogleCalendar();
  const [selected, setSelected] = useState<GoogleFeature[]>(["gmail", "calendar"]);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  useOAuthResultToast();

  if (integrations.isPending) return <Skeleton className="h-64 rounded-xl" />;
  if (integrations.isError) return <ErrorState message={errorMessage(integrations.error)} onRetry={() => integrations.refetch()} />;

  const google = integrations.data.google;
  const account = google.account;
  const now = new Date();

  const startConnect = (features: GoogleFeature[]) =>
    connect.mutate(features, { onError: (e) => toast.error(errorMessage(e)) });

  return (
    <div className="grid gap-6">
      <SettingsCard
        title="Google"
        description="Connect Gmail and Google Calendar. Your Google password and access tokens never reach this browser or the assistant."
        footer={
          account ? (
            <Button variant="ghost" size="sm" className="text-destructive" onClick={() => setConfirmDisconnect(true)}>
              Disconnect Google
            </Button>
          ) : undefined
        }
      >
        {!google.configured ? (
          <div className="grid gap-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm">
            <p className="flex items-center gap-2 font-medium">
              <AlertTriangle className="size-4 text-amber-500" /> Requires setup on the server
            </p>
            <p className="text-muted-foreground">{google.setup_message}</p>
            <p className="text-muted-foreground">
              Create an OAuth client in Google Cloud Console (Gmail API and Google Calendar API enabled) with this
              redirect URI, then set the variables in <code className="text-foreground">.env</code> and restart the
              API. The README has step-by-step instructions.
            </p>
            <code className="bg-background w-fit rounded-md border px-2 py-1 text-xs">{google.redirect_uri}</code>
          </div>
        ) : account ? (
          <div className="grid gap-4">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span className="font-medium">{account.email}</span>
              {account.status === "active" ? (
                <span className="flex items-center gap-1 text-xs text-emerald-600 dark:text-emerald-400">
                  <Check className="size-3.5" /> Connected
                </span>
              ) : (
                <span className="text-destructive text-xs">Needs reconnecting</span>
              )}
            </div>
            {account.status !== "active" && (
              <div className="border-destructive/30 bg-destructive/5 flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-sm">
                <span>{account.last_error ?? "Google no longer accepts the saved sign-in."}</span>
                <Button size="sm" onClick={() => startConnect(account.features)} disabled={connect.isPending}>
                  Reconnect
                </Button>
              </div>
            )}
            <ul className="divide-y rounded-lg border">
              {FEATURES.map((f) => {
                const on = account.features.includes(f.id);
                return (
                  <li key={f.id} className="flex flex-wrap items-start gap-3 p-3">
                    <f.icon className="text-muted-foreground mt-0.5 size-4" />
                    <div className="grid min-w-0 flex-1 gap-0.5">
                      <span className="text-sm font-medium">{f.label}</span>
                      <span className="text-muted-foreground text-xs">{f.description}</span>
                      {f.id === "calendar" && on && (
                        <span className="text-muted-foreground text-xs">
                          {account.calendar_sync_error ? (
                            <span className="text-destructive">Last sync failed: {account.calendar_sync_error}</span>
                          ) : account.calendar_synced_at ? (
                            `Synced ${relativeInstant(account.calendar_synced_at, user.profile.timezone, user.preferences.time_format, now)}`
                          ) : (
                            "Not synced yet"
                          )}
                        </span>
                      )}
                    </div>
                    {on ? (
                      f.id === "calendar" ? (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={sync.isPending || account.status !== "active"}
                          onClick={() =>
                            sync.mutate(undefined, {
                              onSuccess: (r) =>
                                toast.success(
                                  r.created + r.updated + r.removed
                                    ? `Calendar synced: ${r.created} new, ${r.updated} updated, ${r.removed} removed`
                                    : "Calendar is up to date",
                                ),
                              onError: (e) => toast.error(errorMessage(e)),
                            })
                          }
                        >
                          <RefreshCw className={sync.isPending ? "animate-spin" : undefined} /> Sync now
                        </Button>
                      ) : (
                        <span className="text-muted-foreground text-xs">On</span>
                      )
                    ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={connect.isPending}
                        onClick={() => startConnect([...account.features, f.id] as GoogleFeature[])}
                      >
                        Turn on
                      </Button>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        ) : (
          <div className="grid gap-4">
            <fieldset className="grid gap-2">
              <legend className="sr-only">Choose what to connect</legend>
              {FEATURES.map((f) => (
                <label key={f.id} className="hover:bg-muted/40 flex cursor-pointer items-start gap-3 rounded-lg border p-3">
                  <Checkbox
                    className="mt-0.5"
                    checked={selected.includes(f.id)}
                    onCheckedChange={(v) =>
                      setSelected((s) => (v ? [...new Set([...s, f.id])] : s.filter((x) => x !== f.id)))
                    }
                  />
                  <span className="grid gap-0.5">
                    <span className="flex items-center gap-1.5 text-sm font-medium">
                      <f.icon className="text-muted-foreground size-4" /> {f.label}
                    </span>
                    <span className="text-muted-foreground text-xs">{f.description}</span>
                    <span className="text-muted-foreground text-xs">Access: {f.access}</span>
                  </span>
                </label>
              ))}
            </fieldset>
            <div className="flex flex-wrap items-center gap-3">
              <Button onClick={() => startConnect(selected)} disabled={!selected.length || connect.isPending}>
                {connect.isPending ? <Loader2 className="animate-spin" /> : <ExternalLink />} Connect with Google
              </Button>
              <span className="text-muted-foreground text-xs">You&apos;ll confirm the access on Google&apos;s page.</span>
            </div>
          </div>
        )}
      </SettingsCard>

      <AlertDialog open={confirmDisconnect} onOpenChange={setConfirmDisconnect}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Disconnect Google?</AlertDialogTitle>
            <AlertDialogDescription>
              AutoLife revokes its access at Google and deletes the saved sign-in. Copies of your Google Calendar
              events are removed from AutoLife; nothing in your Google account is deleted.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() =>
                disconnect.mutate(undefined, {
                  onSuccess: (r) =>
                    r.revoked_at_google
                      ? toast.success("Google disconnected")
                      : toast.warning(
                          "Disconnected here, but Google couldn't confirm the revocation. You can also remove AutoLife at myaccount.google.com/permissions.",
                        ),
                  onError: (e) => toast.error(errorMessage(e)),
                })
              }
            >
              Disconnect
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

/** Google sends the browser back to /settings?tab=connections&google=connected|error. */
function useOAuthResultToast() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const shown = useRef(false);
  useEffect(() => {
    const result = params.get("google");
    if (!result || shown.current) return;
    shown.current = true;
    if (result === "connected") {
      const missing = params.get("missing");
      if (missing) {
        toast.warning(
          `Google connected, but ${missing.split(",").map((m) => (m === "gmail" ? "Gmail" : "Calendar")).join(" and ")} access wasn't granted. Use “Turn on” to try again.`,
        );
      } else {
        toast.success("Google connected");
      }
    } else {
      toast.error(params.get("message") ?? "Couldn't connect Google.");
    }
    router.replace(`${pathname}?tab=connections`, { scroll: false });
  }, [params, router, pathname]);
}

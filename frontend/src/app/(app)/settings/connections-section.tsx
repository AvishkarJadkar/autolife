"use client";

import { AlertTriangle, CalendarDays, Check, Mail, RefreshCw } from "lucide-react";
import Link from "next/link";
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
import { GoogleButton } from "@/components/brand/google-button";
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
    access: "Read your email, mark it read or unread, and send email you approve. Autolife never deletes mail or changes settings.",
  },
  {
    id: "calendar",
    label: "Google Calendar",
    icon: CalendarDays,
    description: "Your Google events appear in Autolife and planning works around them. Edits sync both ways.",
    access: "View and edit events in your primary calendar.",
  },
];

/**
 * In-product notice of how Google data is used, shown right where people grant access (Google's
 * verification asks for this next to the consent step, not only in the Privacy Policy).
 */
function GoogleDataNotice({ calendar, gmail }: { calendar: boolean; gmail: boolean }) {
  const what = [calendar && "calendar events", gmail && "email"].filter(Boolean).join(" and ") || "Google data";
  return (
    <p className="text-muted-foreground bg-muted/40 rounded-lg p-3 text-xs leading-relaxed">
      Autolife uses your {what} only to show them here, keep them in sync and answer your requests. They are never
      sold, used for ads or used to train AI models, and you can disconnect at any time, which deletes the copies kept
      here. Read how Google data is handled in the{" "}
      <Link href="/privacy#google" className="text-foreground underline underline-offset-2">
        Privacy Policy
      </Link>
      .
    </p>
  );
}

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
  // Only what this server offers through Google sign-in (Gmail can be turned off server-side).
  const offered = FEATURES.filter((f) => google.features_available.includes(f.id));
  const chosen = selected.filter((id) => google.features_available.includes(id));

  const startConnect = (features: GoogleFeature[]) =>
    connect.mutate(features, { onError: (e) => toast.error(errorMessage(e)) });

  return (
    <div className="grid gap-6">
      <SettingsCard
        title="Google"
        description={`Connect ${offered.map((f) => f.label).join(" and ") || "Google"}. Your Google password and access tokens never reach this browser or the assistant.`}
        footer={
          account ? (
            <Button variant="ghost" size="sm" className="text-destructive" onClick={() => setConfirmDisconnect(true)}>
              Disconnect Google
            </Button>
          ) : undefined
        }
      >
        {!google.configured ? (
          <div className="bg-muted/50 grid gap-2 rounded-lg p-4 text-sm">
            <p className="flex items-center gap-2 font-medium">
              <AlertTriangle className="text-muted-foreground size-4" /> Not available yet
            </p>
            <p className="text-muted-foreground">{google.setup_message}</p>
            {/* Setting names are only useful to whoever runs the server, so they stay folded away. */}
            <details className="text-muted-foreground text-xs">
              <summary className="hover:text-foreground w-fit cursor-pointer">Running this server yourself?</summary>
              <div className="mt-2 grid gap-2">
                <p>{google.setup_detail}</p>
                <p>
                  Create an OAuth client in Google Cloud Console with this redirect URI, set the variables in{" "}
                  <code className="text-foreground">.env</code> and restart the API. The README has step-by-step
                  instructions.
                </p>
                <code className="bg-background w-fit rounded-md border px-2 py-1">{google.redirect_uri}</code>
              </div>
            </details>
          </div>
        ) : account ? (
          <div className="grid gap-4">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span className="font-medium">{account.email}</span>
              {account.status === "active" ? (
                <span className="flex items-center gap-1 text-xs text-success">
                  <Check className="size-3.5" /> Connected
                </span>
              ) : (
                <span className="text-destructive text-xs">Needs reconnecting</span>
              )}
            </div>
            {account.status !== "active" && (
              <div className="bg-destructive/8 flex flex-wrap items-center justify-between gap-3 rounded-lg p-3 text-sm">
                <span>{account.last_error ?? "Google no longer accepts the saved sign-in."}</span>
                <GoogleButton onClick={() => startConnect(account.features)} disabled={connect.isPending} pending={connect.isPending}>
                  Reconnect with Google
                </GoogleButton>
              </div>
            )}
            <ul className="divide-hairline rule-t rule-b divide-y">
              {offered.map((f) => {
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
              {offered.map((f) => (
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
            <GoogleDataNotice calendar={chosen.includes("calendar")} gmail={chosen.includes("gmail")} />
            <div className="flex flex-wrap items-center gap-3">
              <GoogleButton
                onClick={() => startConnect(chosen)}
                disabled={!chosen.length || connect.isPending}
                pending={connect.isPending}
              />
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
              Autolife revokes its access at Google and deletes the saved sign-in. Copies of your Google Calendar
              events are removed from Autolife; nothing in your Google account is deleted.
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
                          "Disconnected here, but Google couldn't confirm the revocation. You can also remove Autolife at myaccount.google.com/permissions.",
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

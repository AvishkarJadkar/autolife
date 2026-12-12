"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import { Loader2, Monitor } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { PasswordInput } from "@/components/auth/password-input";
import { Field } from "@/components/common/field";
import { SettingsCard } from "@/components/settings/section";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api, ApiError } from "@/lib/api";
import { describeUserAgent } from "@/lib/user-agent";
import type { ActivityEntry, SessionInfo } from "@/types";

const sessionsKey = ["auth", "sessions"] as const;
const activityKey = ["me", "activity"] as const;

export function SecuritySection() {
  return (
    <div className="grid gap-6">
      <ChangePassword />
      <Sessions />
      <RecentActivity />
    </div>
  );
}

function ChangePassword() {
  const qc = useQueryClient();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const mutation = useMutation({
    mutationFn: () =>
      api("/auth/change-password", { method: "POST", body: { current_password: current, new_password: next } }),
    onSuccess: () => {
      setCurrent("");
      setNext("");
      setErrors({});
      qc.invalidateQueries({ queryKey: sessionsKey });
      qc.invalidateQueries({ queryKey: activityKey });
      toast.success("Password changed. Other devices were signed out.");
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        setErrors(err.code === "invalid_password" ? { current_password: err.message } : err.fieldErrors);
        if (err.code !== "invalid_password" && err.code !== "validation_error") toast.error(err.message);
      } else toast.error("Couldn't change password");
    },
  });
  const tooShort = next.length > 0 && next.length < 10;

  return (
    <SettingsCard
      title="Password"
      description="Changing your password signs you out everywhere else."
      footer={
        <Button disabled={!current || next.length < 10 || mutation.isPending} onClick={() => mutation.mutate()}>
          {mutation.isPending && <Loader2 className="animate-spin" />}
          Update password
        </Button>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="pw-current" label="Current password" error={errors.current_password}>
          <PasswordInput id="pw-current" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        </Field>
        <Field
          id="pw-new"
          label="New password"
          error={errors.new_password ?? (tooShort ? "At least 10 characters" : undefined)}
          hint="At least 10 characters"
        >
          <PasswordInput id="pw-new" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
      </div>
    </SettingsCard>
  );
}

function Sessions() {
  const qc = useQueryClient();
  const sessions = useQuery({ queryKey: sessionsKey, queryFn: () => api<SessionInfo[]>("/auth/sessions") });
  const revoke = useMutation({
    mutationFn: (id: string) => api(`/auth/sessions/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: sessionsKey });
      toast.success("Session signed out");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Couldn't sign out that session"),
  });
  const revokeOthers = useMutation({
    mutationFn: () => api("/auth/sessions/revoke-others", { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: sessionsKey });
      toast.success("Signed out of all other sessions");
    },
    onError: () => toast.error("Couldn't sign out other sessions"),
  });
  const others = (sessions.data ?? []).filter((s) => !s.current).length;

  return (
    <SettingsCard
      title="Active sessions"
      description="Devices currently signed in to your account."
      footer={
        <Button variant="outline" disabled={others === 0 || revokeOthers.isPending} onClick={() => revokeOthers.mutate()}>
          {revokeOthers.isPending && <Loader2 className="animate-spin" />}
          Sign out other sessions
        </Button>
      }
    >
      {sessions.isPending ? (
        <div className="grid gap-3">
          <Skeleton className="h-10" />
          <Skeleton className="h-10" />
        </div>
      ) : sessions.isError ? (
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted-foreground">Couldn&apos;t load sessions.</span>
          <Button variant="outline" size="sm" onClick={() => sessions.refetch()}>
            Retry
          </Button>
        </div>
      ) : (
        <ul className="divide-y">
          {sessions.data.map((s) => (
            <li key={s.id} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
              <div className="bg-muted flex size-8 items-center justify-center rounded-lg">
                <Monitor className="size-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 text-sm font-medium">
                  {describeUserAgent(s.user_agent)}
                  {s.current && <Badge variant="secondary">This device</Badge>}
                </div>
                <div className="text-muted-foreground text-xs">
                  {s.ip_address ?? "Unknown IP"} · Active {formatDistanceToNow(new Date(s.last_seen_at), { addSuffix: true })}
                </div>
              </div>
              {!s.current && (
                <Button variant="ghost" size="sm" disabled={revoke.isPending} onClick={() => revoke.mutate(s.id)}>
                  Sign out
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </SettingsCard>
  );
}

const ACTION_LABELS: Record<string, string> = {
  "auth.signup": "Account created",
  "auth.login": "Signed in",
  "auth.login_failed": "Failed sign-in attempt",
  "auth.logout": "Signed out",
  "auth.password_changed": "Password changed",
  "auth.session_revoked": "Session signed out",
  "auth.other_sessions_revoked": "Other sessions signed out",
  "profile.updated": "Profile updated",
  "preferences.updated": "Preferences updated",
  "onboarding.completed": "Onboarding completed",
};

function RecentActivity() {
  const activity = useQuery({ queryKey: activityKey, queryFn: () => api<ActivityEntry[]>("/me/activity?scope=security") });
  return (
    <SettingsCard title="Recent activity" description="Security-relevant events on your account.">
      {activity.isPending ? (
        <Skeleton className="h-24" />
      ) : activity.isError ? (
        <p className="text-muted-foreground text-sm">Couldn&apos;t load activity.</p>
      ) : activity.data.length === 0 ? (
        <p className="text-muted-foreground text-sm">No activity yet.</p>
      ) : (
        <ul className="grid gap-2.5">
          {activity.data.slice(0, 12).map((a) => (
            <li key={a.id} className="flex items-baseline justify-between gap-4 text-sm">
              <span className={a.action === "auth.login_failed" ? "text-destructive" : undefined}>
                {ACTION_LABELS[a.action] ?? a.action}
              </span>
              <span className="text-muted-foreground shrink-0 text-xs tabular-nums">
                {a.ip_address ? `${a.ip_address} · ` : ""}
                {formatDistanceToNow(new Date(a.created_at), { addSuffix: true })}
              </span>
            </li>
          ))}
        </ul>
      )}
    </SettingsCard>
  );
}

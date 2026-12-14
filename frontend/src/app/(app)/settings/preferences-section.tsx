"use client";

import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { SettingRow, SettingsCard } from "@/components/settings/section";
import { ThemePicker } from "@/components/settings/theme-picker";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useUpdatePreferences } from "@/hooks/use-user";
import { ApiError, api } from "@/lib/api";
import { WEEKDAYS } from "@/lib/profile-options";
import type { PreferencesUpdate, Theme } from "@/types";

export function PreferencesSection() {
  const user = useCurrentUser();
  const prefs = user.preferences;
  const update = useUpdatePreferences();

  const save = (body: PreferencesUpdate, message = "Preferences saved") =>
    update.mutate(body, {
      onSuccess: () => toast.success(message),
      onError: () => toast.error("Couldn't save. Please try again."),
    });

  async function toggleBrowserNotifications(enabled: boolean) {
    if (enabled) {
      if (typeof Notification === "undefined") {
        toast.error("This browser doesn't support notifications.");
        return;
      }
      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        toast.error("Notifications are blocked. Allow them in your browser's site settings.");
        return;
      }
    }
    save({ notify_browser: enabled });
  }

  return (
    <div className="grid gap-6">
      <SettingsCard title="Appearance" description="Saved to your account and applied on every device.">
        <ThemePicker value={prefs.theme as Theme} onChange={(theme) => save({ theme }, "Theme updated")} />
      </SettingsCard>

      <SettingsCard title="Date & time">
        <SettingRow
          title="Clock format"
          htmlFor="pref-clock"
          control={
            <Select value={prefs.time_format} onValueChange={(v) => save({ time_format: v as "12h" | "24h" })}>
              <SelectTrigger id="pref-clock" className="w-40">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="12h">12-hour</SelectItem>
                <SelectItem value="24h">24-hour</SelectItem>
              </SelectContent>
            </Select>
          }
        />
        <SettingRow
          title="Week starts on"
          htmlFor="pref-week"
          control={
            <Select value={String(prefs.week_starts_on)} onValueChange={(v) => save({ week_starts_on: Number(v) })}>
              <SelectTrigger id="pref-week" className="w-40">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {WEEKDAYS.map((d, i) => (
                  <SelectItem key={d} value={String(i)}>
                    {d}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          }
        />
      </SettingsCard>

      <SettingsCard title="Notifications" description="Choose how Autolife reaches you about reminders and updates.">
        <SettingRow
          title="In-app"
          description="Notifications inside Autolife."
          htmlFor="pref-inapp"
          control={<Switch id="pref-inapp" checked={prefs.notify_in_app} onCheckedChange={(v) => save({ notify_in_app: v })} />}
        />
        <SettingRow
          title="Browser"
          description="Desktop notifications while Autolife is open. Requires permission."
          htmlFor="pref-browser"
          control={<Switch id="pref-browser" checked={prefs.notify_browser} onCheckedChange={toggleBrowserNotifications} />}
        />
        <EmailNotificationsRow />
      </SettingsCard>

      <SettingsCard title="Assistant">
        <SettingRow
          title="Daily briefing"
          description="A short summary of your day on the home screen."
          htmlFor="pref-briefing"
          control={<Switch id="pref-briefing" checked={prefs.daily_briefing} onCheckedChange={(v) => save({ daily_briefing: v })} />}
        />
        <SettingRow
          title="What the assistant may do"
          description="Choose per action whether it runs automatically, asks first or is turned off."
          control={
            <Button variant="outline" size="sm" asChild>
              <Link href="/settings?tab=permissions">Permissions</Link>
            </Button>
          }
        />
        <SettingRow
          title="Keep conversations"
          description="Conversations you haven't touched for this long are deleted. Memories are kept until you delete them."
          htmlFor="pref-retention"
          control={
            <Select
              value={String(prefs.conversation_retention_days)}
              onValueChange={(v) => save({ conversation_retention_days: Number(v) as 0 | 7 | 30 | 90 | 365 })}
            >
              <SelectTrigger id="pref-retention" className="w-56">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="7">7 days</SelectItem>
                <SelectItem value="30">30 days</SelectItem>
                <SelectItem value="90">90 days</SelectItem>
                <SelectItem value="365">1 year</SelectItem>
                <SelectItem value="0">Forever</SelectItem>
              </SelectContent>
            </Select>
          }
        />
      </SettingsCard>
    </div>
  );
}

function EmailNotificationsRow() {
  const user = useCurrentUser();
  const update = useUpdatePreferences();
  const [sending, setSending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const on = user.preferences.notify_email;

  let description: string;
  let canTurnOn = true;
  if (!user.email_delivery_available) {
    canTurnOn = false;
    description = "Not available: email delivery isn't set up on this server.";
  } else if (!user.email_verified) {
    canTurnOn = false;
    description = sentTo
      ? `We sent a confirmation link to ${sentTo}. Open it, then come back here.`
      : `Reminders and automation updates sent to ${user.email}. Confirm the address first.`;
  } else {
    description = `Reminders and automation updates sent to ${user.email}.`;
  }

  async function sendLink() {
    setSending(true);
    try {
      await api("/me/email/verification", { method: "POST" });
      setSentTo(user.email);
      toast.success("Confirmation email sent.");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Couldn't send the email.");
    } finally {
      setSending(false);
    }
  }

  return (
    <SettingRow
      title="Email"
      description={description}
      htmlFor="pref-email"
      control={
        <div className="flex items-center gap-3">
          {user.email_delivery_available && !user.email_verified && (
            <Button variant="outline" size="sm" onClick={sendLink} disabled={sending}>
              {sending && <Loader2 className="animate-spin" />}
              {sentTo ? "Send again" : "Confirm address"}
            </Button>
          )}
          <Switch
            id="pref-email"
            checked={on}
            disabled={update.isPending || (!on && !canTurnOn)}
            onCheckedChange={(v) =>
              update.mutate(
                { notify_email: v },
                {
                  onSuccess: () => toast.success(v ? "Email notifications on." : "Email notifications off."),
                  onError: (err) =>
                    toast.error(err instanceof ApiError ? err.message : "Couldn't save. Please try again."),
                },
              )
            }
          />
        </div>
      }
    />
  );
}


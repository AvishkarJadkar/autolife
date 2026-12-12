"use client";

import { toast } from "sonner";
import { SettingRow, SettingsCard } from "@/components/settings/section";
import { ThemePicker } from "@/components/settings/theme-picker";
import { useCurrentUser } from "@/components/shell/user-context";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useUpdatePreferences } from "@/hooks/use-user";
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
        <SettingRow
          title="Email"
          description="Important reminders sent to your inbox, once email delivery is configured on this server."
          htmlFor="pref-email"
          control={<Switch id="pref-email" checked={prefs.notify_email} onCheckedChange={(v) => save({ notify_email: v })} />}
        />
      </SettingsCard>

      <SettingsCard title="Assistant" description="Controls how much your assistant may do without asking.">
        <SettingRow
          title="Daily briefing"
          description="A short summary of your day on the home screen."
          htmlFor="pref-briefing"
          control={<Switch id="pref-briefing" checked={prefs.daily_briefing} onCheckedChange={(v) => save({ daily_briefing: v })} />}
        />
        <SettingRow
          title="Autonomy"
          description="Deleting data, changing existing events and (later) sending email always need your approval."
          htmlFor="pref-autonomy"
          control={
            <Select value={prefs.ai_autonomy} onValueChange={(v) => save({ ai_autonomy: v as "ask" | "auto_reversible" })}>
              <SelectTrigger id="pref-autonomy" className="w-56">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="ask">Ask before every change</SelectItem>
                <SelectItem value="auto_reversible">Make reversible changes freely</SelectItem>
              </SelectContent>
            </Select>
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

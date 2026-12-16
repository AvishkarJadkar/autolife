"use client";

import { ArrowLeft, Command as CommandIcon, Loader2, Mail, CalendarDays, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Logo } from "@/components/brand/logo";
import { ChoiceChip } from "@/components/common/choice-chip";
import { Field } from "@/components/common/field";
import { Kbd } from "@/components/common/kbd";
import { FullPageLoader } from "@/components/common/full-page-loader";
import { TimezoneSelect } from "@/components/common/timezone-select";
import { ThemePicker } from "@/components/settings/theme-picker";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  useCompleteOnboarding,
  useMe,
  useUpdatePreferences,
  useUpdateProfile,
} from "@/hooks/use-user";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, isUnauthenticated } from "@/lib/api";
import { FOCUS_AREAS, LIFESTYLES, WEEKDAYS } from "@/lib/profile-options";
import { canonicalTimezone } from "@/lib/time";
import { cn } from "@/lib/utils";
import type { FocusArea, Lifestyle, Theme, User } from "@/types";
import { useIntegrations } from "@/features/integrations/api";

const STEPS = ["About you", "Your time", "Preferences", "Connections", "Ready"] as const;

type Draft = {
  display_name: string;
  lifestyle: Lifestyle | null;
  timezone: string;
  work_start: string;
  work_end: string;
  focus_areas: FocusArea[];
  theme: Theme;
  time_format: "12h" | "24h";
  week_starts_on: number;
};

function draftFrom(user: User): Draft {
  return {
    display_name: user.profile.display_name,
    lifestyle: (user.profile.lifestyle as Lifestyle | null) ?? null,
    timezone: canonicalTimezone(user.profile.timezone),
    work_start: user.profile.work_start?.slice(0, 5) ?? "09:00",
    work_end: user.profile.work_end?.slice(0, 5) ?? "17:00",
    focus_areas: user.profile.focus_areas as FocusArea[],
    theme: user.preferences.theme as Theme,
    time_format: user.preferences.time_format as "12h" | "24h",
    week_starts_on: user.preferences.week_starts_on,
  };
}

export function OnboardingFlow() {
  const router = useRouter();
  const me = useMe();

  useEffect(() => {
    if (me.data?.onboarding_completed_at) router.replace("/home");
    else if (me.error && isUnauthenticated(me.error)) router.replace("/login?next=/onboarding");
  }, [me.data, me.error, router]);

  if (!me.data || me.data.onboarding_completed_at) {
    const fatal = me.error && !isUnauthenticated(me.error) ? me.error : null;
    return <FullPageLoader error={fatal} onRetry={() => me.refetch()} />;
  }
  return <Wizard user={me.data} />;
}

function Wizard({ user }: { user: User }) {
  const router = useRouter();
  const updateProfile = useUpdateProfile();
  const updatePrefs = useUpdatePreferences();
  const complete = useCompleteOnboarding();
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<Draft>(() => draftFrom(user));
  const [error, setError] = useState<string | null>(null);

  const patch = (p: Partial<Draft>) => setDraft((d) => ({ ...d, ...p }));
  const pending = updateProfile.isPending || updatePrefs.isPending || complete.isPending;

  async function saveStep(): Promise<boolean> {
    setError(null);
    try {
      if (step === 0) {
        await updateProfile.mutateAsync({
          display_name: draft.display_name.trim(),
          lifestyle: draft.lifestyle,
        });
      } else if (step === 1) {
        await updateProfile.mutateAsync({
          timezone: draft.timezone,
          work_start: draft.work_start || null,
          work_end: draft.work_end || null,
        });
      } else if (step === 2) {
        await updateProfile.mutateAsync({ focus_areas: draft.focus_areas });
        await updatePrefs.mutateAsync({
          theme: draft.theme,
          time_format: draft.time_format,
          week_starts_on: draft.week_starts_on,
        });
      } else if (step === STEPS.length - 1) {
        await complete.mutateAsync();
        router.replace("/home");
      }
      return true;
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Couldn't save. Please try again.";
      const fieldMsg = err instanceof ApiError ? Object.values(err.fieldErrors)[0] : undefined;
      setError(fieldMsg ?? msg);
      toast.error(fieldMsg ?? msg);
      return false;
    }
  }

  async function next() {
    if (await saveStep()) setStep((s) => Math.min(s + 1, STEPS.length - 1));
  }

  const canContinue =
    step !== 0 || draft.display_name.trim().length > 0;
  const hoursInvalid =
    step === 1 && !!draft.work_start && !!draft.work_end && draft.work_start >= draft.work_end;

  return (
    <div className="bg-canvas flex min-h-svh flex-col">
      <header className="flex items-center justify-between px-6 py-5">
        <Logo />
        <span className="text-muted-foreground text-xs tabular-nums">
          Step {step + 1} of {STEPS.length}
        </span>
      </header>
      <main className="flex flex-1 justify-center px-4 pt-[6vh] pb-16">
        <div className="w-full max-w-[520px]">
          <Progress value={((step + 1) / STEPS.length) * 100} className="mb-10 h-1" />

          {step === 0 && (
            <StepShell
              title={`Welcome, ${draft.display_name.split(" ")[0] || "there"}`}
              description="A couple of questions so Autolife fits the way you live. You can change any of this later."
            >
              <Field id="ob-name" label="Your name">
                <Input
                  id="ob-name"
                  value={draft.display_name}
                  maxLength={80}
                  onChange={(e) => patch({ display_name: e.target.value })}
                />
              </Field>
              <div className="grid gap-2">
                <p className="text-sm font-medium">What best describes you?</p>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {LIFESTYLES.map((l) => (
                    <button
                      key={l.value}
                      type="button"
                      aria-pressed={draft.lifestyle === l.value}
                      onClick={() => patch({ lifestyle: draft.lifestyle === l.value ? null : l.value })}
                      className={cn(
                        "rounded-xl border px-3.5 py-3 text-left transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                        draft.lifestyle === l.value
                          ? "border-brand bg-brand/8"
                          : "bg-card hover:bg-muted/50",
                      )}
                    >
                      <div className="text-sm font-medium">{l.label}</div>
                      <div className="text-muted-foreground text-xs">{l.description}</div>
                    </button>
                  ))}
                </div>
              </div>
            </StepShell>
          )}

          {step === 1 && (
            <StepShell
              title="Your time"
              description="Reminders and plans are scheduled in your timezone. Working hours help the assistant plan realistic days."
            >
              <Field id="ob-tz" label="Timezone">
                <TimezoneSelect id="ob-tz" value={draft.timezone} onChange={(tz) => patch({ timezone: tz })} />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field id="ob-start" label="Day starts">
                  <Input
                    id="ob-start"
                    type="time"
                    value={draft.work_start}
                    onChange={(e) => patch({ work_start: e.target.value })}
                  />
                </Field>
                <Field id="ob-end" label="Day ends" error={hoursInvalid ? "Must be after the start" : undefined}>
                  <Input
                    id="ob-end"
                    type="time"
                    value={draft.work_end}
                    onChange={(e) => patch({ work_end: e.target.value })}
                    aria-invalid={hoursInvalid}
                  />
                </Field>
              </div>
            </StepShell>
          )}

          {step === 2 && (
            <StepShell title="Make it yours" description="Pick what matters to you right now, and how things should look.">
              <div className="grid gap-2">
                <p className="text-sm font-medium">Focus areas</p>
                <div className="flex flex-wrap gap-2">
                  {FOCUS_AREAS.map((f) => {
                    const selected = draft.focus_areas.includes(f.value);
                    return (
                      <ChoiceChip
                        key={f.value}
                        selected={selected}
                        onClick={() =>
                          patch({
                            focus_areas: selected
                              ? draft.focus_areas.filter((x) => x !== f.value)
                              : [...draft.focus_areas, f.value],
                          })
                        }
                      >
                        {f.label}
                      </ChoiceChip>
                    );
                  })}
                </div>
              </div>
              <div className="grid gap-2">
                <p className="text-sm font-medium">Appearance</p>
                <ThemePicker value={draft.theme} onChange={(t) => patch({ theme: t })} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Field id="ob-clock" label="Clock">
                  <Select value={draft.time_format} onValueChange={(v) => patch({ time_format: v as "12h" | "24h" })}>
                    <SelectTrigger id="ob-clock" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="12h">12-hour (2:30 PM)</SelectItem>
                      <SelectItem value="24h">24-hour (14:30)</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                <Field id="ob-week" label="Week starts on">
                  <Select
                    value={String(draft.week_starts_on)}
                    onValueChange={(v) => patch({ week_starts_on: Number(v) })}
                  >
                    <SelectTrigger id="ob-week" className="w-full">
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
                </Field>
              </div>
            </StepShell>
          )}

          {step === 3 && (
            <StepShell
              title="Connections"
              description="Autolife works fully on its own. Connecting accounts is optional and can be done any time from Settings."
            >
              <ConnectionsOffered />
            </StepShell>
          )}

          {step === 4 && (
            <StepShell title="You're all set" description="Here's how to get around.">
              <div className="grid gap-3">
                <Tip icon={CommandIcon} title="Command menu">
                  Press <Kbd>Ctrl</Kbd> <Kbd>K</Kbd> (or <Kbd>⌘</Kbd> <Kbd>K</Kbd> on Mac) anywhere to jump to any
                  page or change settings.
                </Tip>
                <Tip icon={Sparkles} title="Your assistant">
                  Your assistant will create tasks, reminders and plans from plain language, and it will always ask
                  before doing anything that leaves the app, like sending an email.
                </Tip>
              </div>
            </StepShell>
          )}

          {error && <p role="alert" className="text-destructive mt-4 text-sm">{error}</p>}

          <div className="mt-10 flex items-center justify-between">
            <Button
              variant="ghost"
              onClick={() => setStep((s) => Math.max(0, s - 1))}
              disabled={step === 0 || pending}
              className={cn(step === 0 && "invisible")}
            >
              <ArrowLeft />
              Back
            </Button>
            <Button size="lg" onClick={next} disabled={pending || !canContinue || hoursInvalid} className="min-w-32">
              {pending && <Loader2 className="animate-spin" />}
              {step === STEPS.length - 1 ? "Go to my dashboard" : "Continue"}
            </Button>
          </div>
        </div>
      </main>
    </div>
  );
}

function StepShell({ title, description, children }: { title: string; description: string; children: React.ReactNode }) {
  return (
    <section className="animate-in fade-in slide-in-from-bottom-1 grid gap-6 duration-300">
      <div className="grid gap-1.5">
        <h1 className="font-display text-4xl">{title}</h1>
        <p className="text-muted-foreground text-sm">{description}</p>
      </div>
      {children}
    </section>
  );
}

/** The Google connections this server actually offers; nothing is promised that isn't there. */
function ConnectionsOffered() {
  const integrations = useIntegrations();
  if (integrations.isPending) return <Skeleton className="h-20 rounded-xl" />;
  const google = integrations.data?.google;
  const offered = google?.configured ? google.features_available : [];
  if (!offered.length)
    return (
      <p className="text-muted-foreground text-sm">
        Connecting Google isn&apos;t available on this site yet. Everything in Autolife works without it.
      </p>
    );
  return (
    <>
      <div className="bg-card ring-hairline divide-hairline divide-y rounded-xl ring-1">
        {offered.includes("gmail") && (
          <ConnectionRow icon={Mail} name="Gmail" description="Triage your inbox and draft replies for your approval." />
        )}
        {offered.includes("calendar") && (
          <ConnectionRow icon={CalendarDays} name="Google Calendar" description="See your meetings and plan around them." />
        )}
      </div>
      <p className="text-muted-foreground text-xs">
        Connect any time from Settings → Connections. You&apos;ll confirm exactly what Autolife can access on Google&apos;s
        own page{offered.includes("gmail") ? ", and emails are only ever sent after you approve them" : ""}.
      </p>
    </>
  );
}

function ConnectionRow({ icon: Icon, name, description }: { icon: typeof Mail; name: string; description: string }) {
  return (
    <div className="flex items-center gap-3 px-4 py-3.5">
      <div className="bg-muted flex size-9 items-center justify-center rounded-lg">
        <Icon className="size-4" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium">{name}</div>
        <div className="text-muted-foreground text-xs">{description}</div>
      </div>
      <Badge variant="secondary">Optional</Badge>
    </div>
  );
}

function Tip({ icon: Icon, title, children }: { icon: typeof Mail; title: string; children: React.ReactNode }) {
  return (
    <div className="bg-card ring-hairline flex gap-3 rounded-xl p-4 ring-1">
      <Icon className="text-brand mt-0.5 size-4 shrink-0" />
      <div className="grid gap-1">
        <div className="text-sm font-medium">{title}</div>
        <p className="text-muted-foreground text-sm leading-relaxed">{children}</p>
      </div>
    </div>
  );
}

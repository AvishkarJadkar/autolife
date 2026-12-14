import {
  Bell,
  Bot,
  CalendarDays,
  Check,
  CheckSquare,
  Home,
  Mail,
  NotebookPen,
  Target,
  type LucideIcon,
} from "lucide-react";
import { LogoMark } from "@/components/brand/logo";

const RAIL: LucideIcon[] = [Home, Bot, CheckSquare, CalendarDays, Bell, Mail, NotebookPen, Target];

const STEPS = [
  { label: "Read today's calendar", detail: "3 meetings" },
  { label: "Checked open tasks", detail: "1 due today" },
  { label: "Created a reminder", detail: "Call Mom · 7:00 PM" },
];

const BLOCKS = [
  { time: "10:00 – 11:30", title: "Finish the quarterly report" },
  { time: "14:00 – 15:00", title: "Review pull requests" },
];

/**
 * An illustration of the assistant at work (static markup, not live data). It is hidden
 * from assistive technology; the caption describes it instead.
 */
export function AssistantPreview() {
  return (
    <figure className="relative mx-auto w-full max-w-4xl">
      <div
        aria-hidden
        className="pointer-events-none absolute -inset-x-10 -top-10 -bottom-16 -z-10 bg-[radial-gradient(50%_50%_at_50%_45%,color-mix(in_oklch,var(--brand)_16%,transparent),transparent)]"
      />
      <div
        aria-hidden
        className="bg-card/90 overflow-hidden rounded-2xl border shadow-[0_1px_2px_rgb(0_0_0/0.04),0_24px_64px_-24px_rgb(0_0_0/0.25)] backdrop-blur select-none"
      >
        {/* Window bar */}
        <div className="flex items-center gap-2 border-b px-4 py-2.5">
          <span className="bg-muted-foreground/25 size-2.5 rounded-full" />
          <span className="bg-muted-foreground/25 size-2.5 rounded-full" />
          <span className="bg-muted-foreground/25 size-2.5 rounded-full" />
          <span className="text-muted-foreground ml-3 text-xs">Assistant</span>
        </div>

        <div className="flex">
          {/* Sidebar rail */}
          <div className="bg-canvas hidden flex-col items-center gap-3 border-r px-3 py-4 sm:flex">
            <LogoMark className="mb-1 size-5" />
            {RAIL.map((Icon, i) => (
              <span
                key={i}
                className={
                  i === 1
                    ? "bg-muted text-foreground flex size-7 items-center justify-center rounded-md"
                    : "text-muted-foreground flex size-7 items-center justify-center"
                }
              >
                <Icon className="size-4" />
              </span>
            ))}
          </div>

          {/* Conversation */}
          <div className="min-w-0 flex-1 space-y-4 p-4 text-left sm:p-6">
            <div className="flex justify-end">
              <p className="bg-primary text-primary-foreground max-w-[85%] rounded-2xl rounded-br-md px-4 py-2.5 text-sm">
                Plan my day around my meetings, and remind me to call Mom this evening.
              </p>
            </div>

            <div className="flex gap-3">
              <span className="bg-brand/10 text-brand mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full">
                <Bot className="size-4" />
              </span>
              <div className="min-w-0 flex-1 space-y-3">
                <ul className="space-y-1.5">
                  {STEPS.map((s) => (
                    <li key={s.label} className="flex items-center gap-2 text-sm">
                      <span className="flex size-4 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                        <Check className="size-3" strokeWidth={3} />
                      </span>
                      <span>{s.label}</span>
                      <span className="text-muted-foreground truncate">· {s.detail}</span>
                    </li>
                  ))}
                </ul>

                <p className="text-sm leading-relaxed">
                  You have free time this morning and after lunch. I&apos;d like to add two focus
                  blocks; nothing else on your calendar moves.
                </p>

                <div className="bg-background rounded-xl border p-3.5">
                  <div className="mb-2.5 flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">Add 2 events to your calendar</span>
                    <span className="text-muted-foreground rounded-full border px-2 py-0.5 text-[11px]">
                      Needs your approval
                    </span>
                  </div>
                  <ul className="space-y-1.5">
                    {BLOCKS.map((b) => (
                      <li key={b.title} className="flex items-center gap-3 text-sm">
                        <span className="bg-brand h-4 w-0.5 rounded-full" />
                        <span className="text-muted-foreground w-[6.5rem] shrink-0 tabular-nums">
                          {b.time}
                        </span>
                        <span className="truncate">{b.title}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-3.5 flex gap-2">
                    <span className="bg-primary text-primary-foreground rounded-lg px-3 py-1.5 text-xs font-medium">
                      Approve
                    </span>
                    <span className="rounded-lg border px-3 py-1.5 text-xs font-medium">Not now</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <figcaption className="text-muted-foreground mt-4 text-center text-xs">
        An example: the assistant reads your real schedule and tasks, then asks before changing your
        calendar.
      </figcaption>
    </figure>
  );
}

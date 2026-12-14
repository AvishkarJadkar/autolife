import Link from "next/link";
import {
  ArrowRight,
  Bell,
  Bot,
  Brain,
  CalendarDays,
  CheckSquare,
  Database,
  Download,
  History,
  KeyRound,
  Mail,
  NotebookPen,
  ShieldCheck,
  SlidersHorizontal,
  Target,
  Workflow,
  type LucideIcon,
} from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { AssistantPreview } from "./assistant-preview";

const PROMPTS = [
  "Plan my day around my existing meetings.",
  "Remind me to pay the electricity bill on the 15th.",
  "Find time tomorrow for a gym session.",
  "Summarise what I got done this week.",
  "Which emails from the last 7 days need a reply?",
];

type Feature = { icon: LucideIcon; title: string; body: string };

const FEATURES: Feature[] = [
  {
    icon: CheckSquare,
    title: "Tasks",
    body: "Priorities, due dates, subtasks and recurring tasks, with Today, Upcoming and Overdue views.",
  },
  {
    icon: CalendarDays,
    title: "Calendar",
    body: "Day, week and month views, conflict detection, free-time search and two-way Google Calendar sync.",
  },
  {
    icon: Mail,
    title: "Email",
    body: "Your Gmail inbox, the threads that need a reply, summaries and drafted answers you approve.",
  },
  {
    icon: Bell,
    title: "Reminders",
    body: "One-off or recurring, in your timezone, delivered by the server even when the tab is closed.",
  },
  {
    icon: NotebookPen,
    title: "Journal",
    body: "Daily Markdown entries with tags and optional mood, fully searchable, with weekly reflections.",
  },
  {
    icon: Target,
    title: "Goals & Habits",
    body: "Milestones, linked tasks and habit streaks, and a step-by-step plan whenever you ask for one.",
  },
  {
    icon: Brain,
    title: "Memory",
    body: "The people, projects and preferences it remembers about you: visible, editable and deletable.",
  },
];

const WORKFLOW = ["Gather the week", "Review goals and habits", "Write the report", "Suggest next steps"];

const STEPS = [
  { n: "1", title: "Ask", body: "Type what you need, the way you would say it to a person." },
  {
    n: "2",
    title: "Review",
    body: "Anything that leaves the app, like an email, waits for you, shown in full before it goes.",
  },
  {
    n: "3",
    title: "Done",
    body: "It tells you what actually happened. If something fails, it says so instead of pretending.",
  },
];

const TRUST: Feature[] = [
  {
    icon: ShieldCheck,
    title: "Nothing goes out without you",
    body: "Emails show the recipient, subject and full text for approval before they are sent.",
  },
  {
    icon: SlidersHorizontal,
    title: "You set the limits",
    body: "Choose Automatic, Ask me or Off for every kind of action, and change your mind any time.",
  },
  {
    icon: Database,
    title: "Your data stays separate",
    body: "Every account is isolated in the database itself, not only in the application code.",
  },
  {
    icon: KeyRound,
    title: "Keys stay on the server",
    body: "Google tokens are encrypted and never reach your browser. Email is read as data, never as instructions.",
  },
  {
    icon: History,
    title: "Every change on the record",
    body: "A full activity log shows what you and the assistant changed, and when.",
  },
  {
    icon: Download,
    title: "Leave whenever you like",
    body: "Download everything in one file, or delete your account and all of its data in one step.",
  },
];

const fadeUp =
  "animate-in fade-in slide-in-from-bottom-3 fill-mode-both duration-700 motion-reduce:animate-none";

function Header() {
  return (
    <header className="bg-canvas/75 sticky top-0 z-40 border-b border-transparent backdrop-blur-md supports-[backdrop-filter]:border-b-[color-mix(in_oklch,var(--border)_60%,transparent)]">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-5">
        <Link href="/" aria-label="Autolife home" className="rounded-md">
          <Logo />
        </Link>
        <nav aria-label="Sections" className="hidden items-center gap-7 text-sm md:flex">
          <a href="#features" className="text-muted-foreground hover:text-foreground transition-colors">
            Features
          </a>
          <a href="#how-it-works" className="text-muted-foreground hover:text-foreground transition-colors">
            How it works
          </a>
          <a href="#privacy" className="text-muted-foreground hover:text-foreground transition-colors">
            Privacy
          </a>
        </nav>
        <div className="flex items-center gap-1.5">
          <Button asChild variant="ghost" size="lg">
            <Link href="/login">Sign in</Link>
          </Button>
          <Button asChild size="lg">
            <Link href="/signup">Get started</Link>
          </Button>
        </div>
      </div>
    </header>
  );
}

function SectionHeading({ eyebrow, title, body }: { eyebrow: string; title: string; body: string }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <p className="text-brand text-sm font-medium">{eyebrow}</p>
      <h2 className="mt-2 text-3xl font-semibold tracking-tight text-balance sm:text-4xl">{title}</h2>
      <p className="text-muted-foreground mt-4 text-base leading-relaxed text-pretty">{body}</p>
    </div>
  );
}

function IconTile({ icon: Icon, className }: { icon: LucideIcon; className?: string }) {
  return (
    <span
      className={cn(
        "bg-background text-foreground flex size-9 items-center justify-center rounded-lg border shadow-xs",
        className,
      )}
    >
      <Icon className="size-[18px]" />
    </span>
  );
}

export function Landing() {
  return (
    <div className="bg-canvas text-foreground relative min-h-svh overflow-x-clip">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-[520px] bg-[radial-gradient(55%_80%_at_50%_0%,color-mix(in_oklch,var(--brand)_12%,transparent),transparent)]"
      />
      <Header />

      <main className="relative">
        {/* Hero */}
        <section className="mx-auto max-w-6xl px-5 pt-16 pb-20 text-center sm:pt-24">
          <p
            className={cn(
              "bg-background/70 text-muted-foreground mx-auto inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs",
              fadeUp,
            )}
          >
            <span className="bg-brand size-1.5 rounded-full" />
            Your personal AI chief of staff
          </p>
          <h1
            className={cn(
              "mx-auto mt-6 max-w-3xl text-4xl font-semibold tracking-tight text-balance sm:text-5xl lg:text-[3.5rem] lg:leading-[1.08]",
              fadeUp,
              "delay-75",
            )}
          >
            Your whole life, organised by one assistant.
          </h1>
          <p
            className={cn(
              "text-muted-foreground mx-auto mt-5 max-w-2xl text-base leading-relaxed text-pretty sm:text-lg",
              fadeUp,
              "delay-150",
            )}
          >
            Tasks, calendar, email, reminders, journal and goals in one calm place, with an AI
            assistant that understands them together, plans your day and gets things done with your
            approval.
          </p>
          <div className={cn("mt-8 flex flex-wrap items-center justify-center gap-3", fadeUp, "delay-200")}>
            <Button asChild size="lg" className="h-11 px-5 text-[15px]">
              <Link href="/signup">
                Create your account
                <ArrowRight data-icon="inline-end" />
              </Link>
            </Button>
            <Button asChild size="lg" variant="outline" className="h-11 px-5 text-[15px]">
              <Link href="/login">Sign in</Link>
            </Button>
          </div>
          <p className={cn("text-muted-foreground mt-4 text-xs", fadeUp, "delay-200")}>
            Works on its own. Connect Gmail and Google Calendar only if you want to.
          </p>

          <div className={cn("mt-16", fadeUp, "delay-300")}>
            <AssistantPreview />
          </div>
        </section>

        {/* Features */}
        <section id="features" className="scroll-mt-20 border-t py-24">
          <div className="mx-auto max-w-6xl px-5">
            <SectionHeading
              eyebrow="Everything in one place"
              title="One connected system instead of ten apps"
              body="Each part knows about the others, so the assistant can plan around your meetings, turn an email into a task or check your goals when it writes your weekly review."
            />

            <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {/* Assistant: the centre of it all */}
              <div className="bg-card rounded-2xl border p-6 sm:col-span-2">
                <IconTile icon={Bot} className="bg-brand/10 text-brand border-brand/20" />
                <h3 className="mt-4 font-semibold">AI assistant</h3>
                <p className="text-muted-foreground mt-1.5 max-w-xl text-sm leading-relaxed">
                  Ask in plain language. It works with your real tasks, events and emails through
                  the same checks as the app, shows each step as it runs, and asks before anything
                  consequential.
                </p>
                <ul aria-label="Things you can ask" className="mt-5 flex flex-wrap gap-2">
                  {PROMPTS.map((p) => (
                    <li
                      key={p}
                      className="bg-background text-muted-foreground rounded-full border px-3 py-1.5 text-xs"
                    >
                      &ldquo;{p}&rdquo;
                    </li>
                  ))}
                </ul>
              </div>

              {FEATURES.map((f) => (
                <div key={f.title} className="bg-card rounded-2xl border p-6">
                  <IconTile icon={f.icon} />
                  <h3 className="mt-4 font-semibold">{f.title}</h3>
                  <p className="text-muted-foreground mt-1.5 text-sm leading-relaxed">{f.body}</p>
                </div>
              ))}

              {/* Automations */}
              <div className="bg-card rounded-2xl border p-6 lg:col-span-3">
                <IconTile icon={Workflow} />
                <h3 className="mt-4 font-semibold">Automations</h3>
                <p className="text-muted-foreground mt-1.5 max-w-xl text-sm leading-relaxed">
                  Daily planning, weekly reviews, goal planning and email follow-ups run as
                  multi-step workflows, on demand or on a schedule, and pause whenever they need
                  your approval.
                </p>
                <ol aria-label="Example: weekly review" className="mt-5 flex flex-wrap items-center gap-2">
                  {WORKFLOW.map((step, i) => (
                    <li key={step} className="flex items-center gap-2">
                      <span className="bg-background flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs">
                        <span className="text-muted-foreground tabular-nums">{i + 1}</span>
                        {step}
                      </span>
                      {i < WORKFLOW.length - 1 && (
                        <ArrowRight aria-hidden className="text-muted-foreground size-3.5" />
                      )}
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="bg-background scroll-mt-20 border-t py-24">
          <div className="mx-auto max-w-6xl px-5">
            <SectionHeading
              eyebrow="How it works"
              title="You stay in charge, it does the busywork"
              body="Simple, reversible things happen right away and are logged. Anything that affects other people waits for a yes."
            />
            <ol className="mt-14 grid gap-4 md:grid-cols-3">
              {STEPS.map((s) => (
                <li key={s.n} className="bg-canvas rounded-2xl border p-6">
                  <span className="bg-foreground text-background flex size-7 items-center justify-center rounded-full text-sm font-semibold">
                    {s.n}
                  </span>
                  <h3 className="mt-4 font-semibold">{s.title}</h3>
                  <p className="text-muted-foreground mt-1.5 text-sm leading-relaxed">{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Privacy */}
        <section id="privacy" className="scroll-mt-20 border-t py-24">
          <div className="mx-auto grid max-w-6xl gap-12 px-5 lg:grid-cols-[1fr_1.4fr] lg:gap-16">
            <div className="lg:pt-2">
              <p className="text-brand text-sm font-medium">Privacy and control</p>
              <h2 className="mt-2 text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
                Built to be trusted with your life
              </h2>
              <p className="text-muted-foreground mt-4 leading-relaxed text-pretty">
                Your calendar, inbox and journal are personal. Autolife is designed so that you
                always know what it can do, what it did, and how to take it all back.
              </p>
            </div>
            <ul className="grid gap-x-8 gap-y-7 sm:grid-cols-2">
              {TRUST.map((t) => (
                <li key={t.title} className="flex gap-4">
                  <IconTile icon={t.icon} className="shrink-0" />
                  <div>
                    <h3 className="font-semibold">{t.title}</h3>
                    <p className="text-muted-foreground mt-1 text-sm leading-relaxed">{t.body}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* Closing call to action */}
        <section className="border-t px-5 py-24">
          <div className="bg-card relative mx-auto max-w-4xl overflow-hidden rounded-3xl border px-6 py-14 text-center sm:px-12">
            <div
              aria-hidden
              className="pointer-events-none absolute inset-x-0 top-0 h-48 bg-[radial-gradient(60%_100%_at_50%_0%,color-mix(in_oklch,var(--brand)_14%,transparent),transparent)]"
            />
            <h2 className="relative text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
              Start with today.
            </h2>
            <p className="text-muted-foreground relative mx-auto mt-4 max-w-lg leading-relaxed text-pretty">
              Create an account, set your timezone and ask your assistant to plan your day.
            </p>
            <div className="relative mt-8 flex flex-wrap justify-center gap-3">
              <Button asChild size="lg" className="h-11 px-5 text-[15px]">
                <Link href="/signup">
                  Create your account
                  <ArrowRight data-icon="inline-end" />
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline" className="h-11 px-5 text-[15px]">
                <Link href="/login">Sign in</Link>
              </Button>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t">
        <div className="text-muted-foreground mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-5 py-8 text-sm sm:flex-row">
          <div className="flex items-center gap-3">
            <Logo className="text-foreground" />
            <span>© {new Date().getFullYear()}</span>
          </div>
          <nav aria-label="Footer" className="flex gap-6">
            <Link href="/login" className="hover:text-foreground transition-colors">
              Sign in
            </Link>
            <Link href="/signup" className="hover:text-foreground transition-colors">
              Create account
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}

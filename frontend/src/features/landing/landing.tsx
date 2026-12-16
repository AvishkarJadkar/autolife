import Link from "next/link";
import type { CSSProperties } from "react";
import { Logo } from "@/components/brand/logo";
import { cn } from "@/lib/utils";
import { AssistantDemo } from "./assistant-demo";
import { ContextFlow } from "./context-flow";
import { LandingHeader } from "./landing-header";
import { LayersView } from "./layers-view";
import { type Callout, WeekCloud } from "./week-cloud";
import { clock, DAYS, figure, FOUND, hoursOn, WEEK } from "./week-data";
import "./landing.css";

/** What you can say, and what actually happens. Every line is a shipped tool. */
const ASKS = [
  { say: "Plan my day around my meetings.", does: "Reads today’s calendar and open tasks, then proposes focus blocks." },
  { say: "Remind me to pay the electricity bill on the 15th.", does: "Sets a reminder in your timezone, sent by the server." },
  { say: "Find time tomorrow for a gym session.", does: "Searches your free time. Existing events never move." },
  { say: "Which emails from the last 7 days need a reply?", does: "Finds unanswered threads and drafts replies for you to approve." },
  { say: "Summarise what I got done this week.", does: "Turns finished tasks, habits and journal entries into a short review." },
];

const MODULES = [
  { name: "Tasks", line: "Priorities, subtasks and repeats, with Today, Upcoming and Overdue." },
  { name: "Calendar", line: "Day, week and month, conflict checks and Google Calendar sync." },
  { name: "Reminders", line: "One-off or repeating, delivered even when the tab is closed." },
  { name: "Email", line: "The Gmail threads that need you, and replies you approve." },
  { name: "Journal", line: "Daily Markdown entries, optional mood, weekly reflections." },
  { name: "Goals and habits", line: "Milestones, linked tasks and streaks." },
  { name: "Memory", line: "What it knows about you, editable and deletable." },
  { name: "Automations", line: "Daily plans and weekly reviews, on demand or on a schedule." },
];

/** The three kinds of action, as the backend enforces them. */
const RULES = [
  { name: "Reading", line: "Looking at your calendar, tasks or inbox runs straight away, within what you allow." },
  { name: "Changing your own things", line: "Creating a task or a reminder happens at once, and is logged so you can see it." },
  { name: "Reaching other people", line: "Sending an email or changing a shared event waits until you say yes." },
];

/** An example of the activity log, as the app records it. */
const LOG = [
  { at: "08:41", what: "Read today’s calendar", who: "Assistant", state: "Done" },
  { at: "08:41", what: "Checked open tasks", who: "Assistant", state: "Done" },
  { at: "08:42", what: "Created a reminder to call Mom at 19:00", who: "Assistant", state: "Done" },
  { at: "08:42", what: "Add 2 focus blocks to your calendar", who: "Assistant", state: "Waiting for you", live: true },
  { at: "08:44", what: "Email draft to rahul@example.com", who: "Assistant", state: "Waiting for you" },
];

const TRUST = [
  { title: "Nothing goes out without you", body: "Emails show the recipient, subject and full text before they are sent." },
  { title: "You set the limits", body: "Automatic, Ask me or Off, for every kind of action." },
  { title: "Your data stays separate", body: "Every account is isolated in the database itself." },
  { title: "Keys stay on the server", body: "Google tokens are encrypted and never reach your browser." },
  { title: "Every change on the record", body: "An activity log of what you and the assistant changed." },
  { title: "Leave whenever you like", body: "Export everything in one file, or delete it all in one step." },
];

const POINTS = [
  { title: "Nothing to re-enter", body: "It reads your inbox and calendar where they already live, once you connect them." },
  { title: "One plan, not five apps", body: "Events, tasks, follow-ups and reminders land in the same week." },
  { title: "Ask instead of searching", body: "“What did I promise Akash?” It remembers what you asked it to keep." },
];

const container = "mx-auto w-full max-w-6xl px-5 sm:px-8";
const at = (i: number) => ({ "--i": i }) as CSSProperties;

const [freeDay, freeStart, freeEnd] = FOUND[0];
const busiest = [0, 1, 2, 3, 4, 5, 6].reduce((a, d) => (hoursOn(d) > hoursOn(a) ? d : a), 0);

const HERO_CALLOUTS: Callout[] = [
  {
    day: freeDay,
    hour: (freeStart + freeEnd) / 2,
    lift: 0,
    label: `Found, ${DAYS[freeDay]} from ${clock(freeStart)}`,
    value: figure(freeEnd - freeStart),
    unit: "h free",
    found: true,
  },
  {
    day: busiest,
    hour: 10,
    lift: 4.6,
    label: `${DAYS[busiest]} in meetings`,
    value: figure(hoursOn(busiest)),
    unit: "h",
  },
];

function Hero() {
  return (
    <section aria-labelledby="hero-head" className="hero relative isolate overflow-hidden">
      <div className={cn(container, "relative z-10 pt-28 lg:flex lg:min-h-svh lg:items-center lg:pt-24 lg:pb-16")}>
        <div className="max-w-[560px]">
          <h1 id="hero-head" style={at(0)} className="rise landing-h1">
            Your whole life, organised by one assistant.
          </h1>
          <p style={at(1)} className="rise landing-lead mt-6 max-w-[40ch]">
            It plans your day from your real calendar, and asks before it acts.
          </p>
          <div style={at(2)} className="rise mt-10 flex flex-wrap gap-3">
            <Link href="/signup" className="pill">
              Create your account
            </Link>
            <Link href="/login" className="pill pill--line">
              Sign in
            </Link>
          </div>
          <dl style={at(3)} aria-label="The example week" className="rise readout ticks mt-14">
            <div>
              <dt>Meetings</dt>
              <dd className="num">{WEEK.meetings}</dd>
            </div>
            <div>
              <dt>In meetings</dt>
              <dd className="num">
                {figure(WEEK.meetingHours)}
                <span className="u">&thinsp;h</span>
              </dd>
            </div>
            <div>
              <dt>Tasks due</dt>
              <dd className="num">{WEEK.tasksDue}</dd>
            </div>
            <div>
              <dt>Free time found</dt>
              <dd className="num">
                <span aria-hidden className="live-dot" />
                {figure(WEEK.foundHours)}
                <span className="u">&thinsp;h</span>
              </dd>
            </div>
          </dl>
          <p style={at(3)} className="rise text-muted-foreground mt-3 text-sm">
            An example week, drawn as points: meetings stand up, free time shows in green.
          </p>
        </div>
      </div>
      <WeekCloud className="hero-cloud" callouts={HERO_CALLOUTS} centerY={0.56} zoom={1.3} yaw={-0.55} pitch={0.74} />
    </section>
  );
}

function Connected() {
  return (
    <section id="connected" aria-labelledby="connected-head" className="scroll-mt-16 pt-24 pb-8 lg:pt-36">
      <div className={container}>
        <h2 id="connected-head" className="landing-h2 reveal max-w-[18ch]">
          Everything you run your life on, in one place.
        </h2>
        <dl className="mt-12 grid gap-8 sm:grid-cols-3 sm:gap-10">
          {POINTS.map((p) => (
            <div key={p.title} className="reveal">
              <dt className="font-normal">{p.title}</dt>
              <dd className="text-muted-foreground mt-2 leading-relaxed">{p.body}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-16 lg:mt-20">
          <ContextFlow />
        </div>
      </div>
    </section>
  );
}

function Asks() {
  return (
    <section id="features" className="scroll-mt-16 py-24 lg:py-36">
      <div className={cn(container, "grid grid-cols-1 gap-14 lg:grid-cols-[minmax(0,6fr)_minmax(0,5fr)] lg:gap-16")}>
        <div>
          <h2 className="landing-h2 reveal max-w-[14ch]">Ask in plain words</h2>
          <p className="landing-lead reveal mt-5 max-w-md">
            It works on your real tasks, events and email, through the same checks as the app.
          </p>
          <dl className="rule-t mt-10">
            {ASKS.map((a) => (
              <div key={a.say} className="reveal rule-b grid gap-1.5 py-5 sm:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] sm:gap-8">
                <dt className="text-[1.0625rem] leading-snug font-normal">“{a.say}”</dt>
                <dd className="text-muted-foreground leading-relaxed">{a.does}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="reveal lg:sticky lg:top-28 lg:self-start">
          <AssistantDemo />
        </div>
      </div>
    </section>
  );
}

function Layers() {
  return (
    <section className="band py-24 lg:py-36">
      <div className={container}>
        <LayersView />
        <dl className="mt-24 grid grid-cols-1 gap-x-10 sm:grid-cols-2 lg:grid-cols-4">
          {MODULES.map((m) => (
            <div key={m.name} className="reveal rule-t py-5">
              <dt className="font-normal">{m.name}</dt>
              <dd className="text-muted-foreground mt-1 text-[15px] leading-relaxed">{m.line}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function HowItWorks() {
  return (
    <section id="how-it-works" className="scroll-mt-16 py-24 lg:py-36">
      <div className={cn(container, "grid grid-cols-1 gap-14 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-16")}>
        <div>
          <h2 className="landing-h2 reveal max-w-[12ch]">You stay in charge</h2>
          <p className="landing-lead reveal mt-5 max-w-md">Three kinds of action, three rules.</p>
          <ol className="rule-t mt-10">
            {RULES.map((r, i) => (
              <li key={r.name} className="reveal rule-b grid grid-cols-[2rem_minmax(0,1fr)] py-5">
                <span className="num text-muted-foreground">{i + 1}</span>
                <span>
                  <span className="block font-normal">{r.name}</span>
                  <span className="text-muted-foreground mt-1 block leading-relaxed">{r.line}</span>
                </span>
              </li>
            ))}
          </ol>
        </div>
        <figure className="reveal min-w-0 lg:pt-3">
          <div className="ticks overflow-x-auto p-5 sm:p-6">
            <table className="log w-full min-w-[34rem] text-sm">
              <caption className="font-display pb-4 text-left text-xl font-normal">Activity</caption>
              <thead>
                <tr>
                  <th scope="col">Time</th>
                  <th scope="col">What</th>
                  <th scope="col">By</th>
                  <th scope="col">State</th>
                </tr>
              </thead>
              <tbody>
                {LOG.map((row) => (
                  <tr key={row.what}>
                    <td className="num">{row.at}</td>
                    <td>{row.what}</td>
                    <td className="text-muted-foreground">{row.who}</td>
                    <td className={row.live ? "text-foreground" : "text-muted-foreground"}>
                      {row.live && <span aria-hidden className="live-dot" />}
                      {row.state}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <figcaption className="text-muted-foreground mt-3 text-sm">
            An example of the activity log. Everything the assistant does is recorded there.
          </figcaption>
        </figure>
      </div>
    </section>
  );
}

function Privacy() {
  return (
    <section id="privacy" className="scroll-mt-16 py-24 lg:py-36">
      <div className={cn(container, "grid grid-cols-1 gap-14 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-16")}>
        <div className="reveal">
          <div className="statement ticks">
            <p className="num statement__figure">0</p>
            <p className="text-muted-foreground mt-3">emails sent without your yes</p>
          </div>
        </div>
        <div>
          <h2 className="landing-h2 reveal max-w-[16ch]">Built to be trusted with your life</h2>
          <p className="landing-lead reveal mt-5 max-w-md">
            You always know what it can do, what it did, and how to take it all back.
          </p>
          <dl className="mt-10 grid grid-cols-1 gap-x-10 sm:grid-cols-2">
            {TRUST.map((t) => (
              <div key={t.title} className="reveal rule-t py-5">
                <dt className="font-normal">{t.title}</dt>
                <dd className="text-muted-foreground mt-1 text-[15px] leading-relaxed">{t.body}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
}

function Closing() {
  return (
    <section className="band">
      <div className={cn(container, "reveal flex flex-col items-start gap-8 py-24 sm:flex-row sm:items-end sm:justify-between lg:py-32")}>
        <div>
          <h2 className="landing-h1">Start with today.</h2>
          <p className="landing-lead mt-5 max-w-md">Create an account, set your timezone and ask for a plan.</p>
        </div>
        <Link href="/signup" className="pill shrink-0">
          Create your account
        </Link>
      </div>
    </section>
  );
}

export function Landing() {
  return (
    <div className="landing bg-background text-foreground min-h-svh">
      <LandingHeader />
      <main>
        <Hero />
        <Connected />
        <Asks />
        <Layers />
        <HowItWorks />
        <Privacy />
        <Closing />
      </main>
      <footer className="rule-t">
        <div className={cn(container, "text-muted-foreground flex flex-col items-start justify-between gap-4 py-10 text-sm sm:flex-row sm:items-center")}>
          <div className="flex items-center gap-4">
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
            <Link href="/privacy" className="hover:text-foreground transition-colors">
              Privacy
            </Link>
            <Link href="/terms" className="hover:text-foreground transition-colors">
              Terms
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}

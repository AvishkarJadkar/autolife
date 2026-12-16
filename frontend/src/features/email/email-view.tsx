"use client";

import {
  AlarmClock,
  ArrowLeft,
  CircleAlert,
  Download,
  File as FileIcon,
  FileImage,
  FileText,
  ExternalLink,
  Inbox,
  ListTodo,
  Loader2,
  Mail,
  MailQuestion,
  MailOpen,
  Paperclip,
  PenLine,
  RefreshCw,
  Reply,
  Search,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { EmptyState, ErrorState } from "@/components/common/empty-state";
import { Page, PageHeader } from "@/components/common/page";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useConnectGoogle, useGoogleFeature } from "@/features/integrations/api";
import { ReminderDialog, type ReminderDialogState } from "@/features/reminders/reminder-dialog";
import { ApiError } from "@/lib/api";
import { addDays, dateToZoned, formatInstant, relativeDay, todayIn } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { EmailMessage, GoogleFeature, EmailView as View, ThreadDetail, ThreadSummary } from "@/types";
import { EmailFrame } from "./email-frame";
import { useEmailToTask, useIsUnread, usePrefetchThread, useSendEmail, useSetUnread, useSummarizeThread, useThread, useThreads } from "./api";

const VIEWS: { id: View; label: string }[] = [
  { id: "inbox", label: "Inbox" },
  { id: "needs_reply", label: "Needs reply" },
  { id: "sent", label: "Sent" },
  { id: "all", label: "All mail" },
];

export function EmailView() {
  const gmail = useGoogleFeature("gmail");
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const rawView = params.get("view") as View | null;
  const view: View = VIEWS.some((v) => v.id === rawView) ? (rawView as View) : "inbox";
  const threadId = params.get("thread");
  const [draft, setDraft] = useState(params.get("q") ?? "");
  const q = params.get("q") ?? "";
  const [composeOpen, setComposeOpen] = useState(false);

  const nav = (next: Record<string, string | null>) => {
    const sp = new URLSearchParams(params);
    for (const [k, v] of Object.entries(next)) {
      if (v) sp.set(k, v);
      else sp.delete(k);
    }
    router.replace(`${pathname}${sp.size ? `?${sp}` : ""}`, { scroll: false });
  };

  const header = (
    <PageHeader
      title="Email"
      description={gmail.account ? gmail.account.email : "Your Gmail inbox, triaged with your assistant."}
      actions={
        gmail.connected ? (
          <Button size="sm" onClick={() => setComposeOpen(true)}>
            <PenLine /> Compose
          </Button>
        ) : undefined
      }
    />
  );

  if (gmail.isPending)
    return (
      <Page>
        {header}
        <Skeleton className="h-96 rounded-xl" />
      </Page>
    );
  if (gmail.isError)
    return (
      <Page>
        {header}
        <ErrorState message={errorMessage(gmail.error)} onRetry={() => gmail.refetch()} />
      </Page>
    );

  if (!gmail.connected) {
    const google = gmail.google!;
    const reauth = gmail.account?.status === "reauth_required" && gmail.account.features.includes("gmail");
    // Gmail through Google sign-in can be off on this server, or Google not set up at all.
    const unavailable = !google.configured || !google.features_available.includes("gmail");
    return (
      <Page>
        {header}
        <div className="bg-card ring-hairline rounded-xl ring-1">
          <EmptyState
            icon={reauth ? CircleAlert : Mail}
            title={
              unavailable
                ? "Gmail isn't available yet"
                : reauth
                  ? "Reconnect Google to keep using Gmail"
                  : "Connect Gmail"
            }
            description={
              unavailable
                ? "Connecting Gmail isn't available on this site yet. Tasks, calendar and everything else work without it."
                : reauth
                  ? "Google no longer accepts AutoLife's saved sign-in (it may have been revoked or expired)."
                  : "See what needs a reply, get thread summaries, turn emails into tasks and send replies you approve."
            }
            action={
              unavailable ? undefined : (
                <Button asChild size="sm">
                  <Link href="/settings?tab=connections">Open Connections</Link>
                </Button>
              )
            }
          />
        </div>
      </Page>
    );
  }

  return (
    <Page className="max-w-6xl">
      {header}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Tabs value={view} onValueChange={(v) => nav({ view: v === "inbox" ? null : v, thread: null })}>
          <TabsList>
            {VIEWS.map((v) => (
              <TabsTrigger key={v.id} value={v.id}>
                {v.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <form
          className="relative w-full sm:w-72"
          onSubmit={(e) => {
            e.preventDefault();
            nav({ q: draft.trim() || null, thread: null });
          }}
        >
          <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2" />
          <Input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Search mail (Gmail syntax)"
            aria-label="Search mail"
            className="pr-8 pl-8"
            maxLength={300}
          />
          {q && (
            <button
              type="button"
              aria-label="Clear search"
              className="text-muted-foreground hover:text-foreground absolute top-1/2 right-2 -translate-y-1/2"
              onClick={() => {
                setDraft("");
                nav({ q: null, thread: null });
              }}
            >
              <X className="size-4" />
            </button>
          )}
        </form>
      </div>

      {gmail.account && !gmail.account.gmail_read_sync && <ReadSyncNotice features={gmail.account.features} />}

      <div className="grid gap-4 md:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
        <div className={cn(threadId && "hidden md:block")}>
          <ThreadList view={view} q={q} selected={threadId} onSelect={(id) => nav({ thread: id })} />
        </div>
        <div className={cn(!threadId && "hidden md:block")}>
          {threadId ? (
            <ThreadReader key={threadId} id={threadId} onBack={() => nav({ thread: null })} />
          ) : (
            <div className="bg-card ring-hairline hidden h-full min-h-80 rounded-xl ring-1 md:block">
              <EmptyState icon={Inbox} title="Select a conversation" description="Read it here, summarise it, reply or turn it into a task." />
            </div>
          )}
        </div>
      </div>

      <Dialog open={composeOpen} onOpenChange={setComposeOpen}>
        <DialogContent className="sm:max-w-xl">
          <DialogHeader>
            <DialogTitle>New email</DialogTitle>
            <DialogDescription>Sent from your Gmail.</DialogDescription>
          </DialogHeader>
          <Composer initial={{ to: "", cc: "", subject: "", body: "" }} onCancel={() => setComposeOpen(false)} />
        </DialogContent>
      </Dialog>
    </Page>
  );
}

function ReadSyncNotice({ features }: { features: GoogleFeature[] }) {
  const connect = useConnectGoogle();
  return (
    <div className="bg-muted/50 mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg px-4 py-3 text-sm">
      <span className="text-muted-foreground">
        Reconnect Google once so opened emails are marked as read in Gmail too. AutoLife now asks for permission to change
        read status (it never deletes mail).
      </span>
      <Button
        size="sm"
        variant="outline"
        disabled={connect.isPending}
        onClick={() => connect.mutate(features, { onError: (e) => toast.error(errorMessage(e)) })}
      >
        Reconnect Google
      </Button>
    </div>
  );
}

// ── list ──────────────────────────────────────────────────────────────────────

function ThreadList({
  view,
  q,
  selected,
  onSelect,
}: {
  view: View;
  q: string;
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  const threads = useThreads(view, q, true);
  const items = useMemo(() => threads.data?.pages.flatMap((p) => p.items) ?? [], [threads.data]);

  if (threads.isPending)
    return (
      <div className="grid gap-2">
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-18 rounded-xl" />
        ))}
      </div>
    );
  if (threads.isError) return <ErrorState message={errorMessage(threads.error)} onRetry={() => threads.refetch()} />;
  if (!items.length)
    return (
      <div className="bg-card ring-hairline rounded-xl ring-1">
        <EmptyState
          icon={view === "needs_reply" ? MailQuestion : Inbox}
          title={q ? "No matching email" : view === "needs_reply" ? "Nothing waiting on you" : "No email here"}
          description={
            view === "needs_reply" && !q
              ? "No recent inbox conversations look like they're waiting for your answer."
              : undefined
          }
        />
      </div>
    );

  return (
    <div className="grid gap-2">
      {view === "needs_reply" && (
        <p className="text-muted-foreground px-1 text-xs">
          Recent conversations where someone else wrote last and seems to expect an answer. It&apos;s a best guess, not a rule.
        </p>
      )}
      <ul className="stagger bg-card ring-hairline divide-hairline divide-y overflow-hidden rounded-xl ring-1">
        {items.map((t) => (
          <ThreadRow key={t.id} thread={t} active={t.id === selected} onClick={() => onSelect(t.id)} />
        ))}
      </ul>
      {threads.hasNextPage && (
        <Button variant="ghost" size="sm" onClick={() => threads.fetchNextPage()} disabled={threads.isFetchingNextPage}>
          {threads.isFetchingNextPage && <Loader2 className="animate-spin" />} Load more
        </Button>
      )}
      <div className="flex justify-center">
        <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={() => threads.refetch()} disabled={threads.isFetching}>
          <RefreshCw className={cn(threads.isFetching && "animate-spin")} /> Refresh
        </Button>
      </div>
    </div>
  );
}

function ThreadRow({ thread, active, onClick }: { thread: ThreadSummary; active: boolean; onClick: () => void }) {
  const user = useCurrentUser();
  const tz = user.profile.timezone;
  const names = thread.participants.map((p) => p.name || p.email.split("@")[0]).join(", ") || "(no sender)";
  const prefetch = usePrefetchThread();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Load the thread once the pointer rests on it briefly (not for every row it passes over).
  const warm = () => {
    if (timer.current) return;
    timer.current = setTimeout(() => void prefetch(thread.id), 120);
  };
  const cool = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };
  return (
    <li>
      <button
        type="button"
        onClick={onClick}
        onPointerEnter={warm}
        onPointerLeave={cool}
        onFocus={() => void prefetch(thread.id)}
        aria-current={active || undefined}
        className={cn(
          "hover:bg-muted/50 grid w-full min-w-0 grid-cols-[minmax(0,1fr)] gap-0.5 border-l-2 border-transparent px-4 py-3 text-left transition-colors",
          active && "bg-muted border-l-foreground/60",
        )}
      >
        <span className="flex min-w-0 items-center gap-2">
          <span
            className={cn("size-1.5 shrink-0 rounded-full", thread.unread ? "bg-brand" : "bg-transparent")}
            aria-label={thread.unread ? "Unread" : undefined}
          />
          <span className={cn("min-w-0 flex-1 truncate text-sm", thread.unread ? "font-semibold" : "text-muted-foreground")}>{names}</span>
          {thread.message_count > 1 && <span className="text-muted-foreground text-xs">{thread.message_count}</span>}
          <span className={cn("shrink-0 text-xs tabular-nums", thread.unread ? "text-foreground font-medium" : "text-muted-foreground")}>
            {shortWhen(thread.last_message_at, tz, user.preferences.time_format)}
          </span>
        </span>
        <span className={cn("line-clamp-2 pl-3.5 text-sm [overflow-wrap:anywhere]", thread.unread ? "font-medium" : "text-foreground/75")}>
          {thread.subject || "(no subject)"}
        </span>
        <span className="text-muted-foreground flex min-w-0 items-start gap-2 pl-3.5 text-xs">
          <span className="line-clamp-2 min-w-0 flex-1 [overflow-wrap:anywhere]">{thread.snippet}</span>
          {thread.needs_reply && (
            <span className="shrink-0 rounded-full border border-warning/40 px-1.5 py-px text-[0.65rem] text-warning-ink">
              Needs reply
            </span>
          )}
        </span>
      </button>
    </li>
  );
}

function shortWhen(iso: string, tz: string, timeFormat: string): string {
  const { day } = dateToZoned(iso, tz);
  const today = todayIn(tz);
  if (day === today) return formatInstant(iso, tz, timeFormat);
  const d = new Date(`${day}T00:00:00`);
  return d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    ...(day.slice(0, 4) !== today.slice(0, 4) && { year: "numeric" }),
  });
}

// ── reader ────────────────────────────────────────────────────────────────────

function ThreadReader({ id, onBack }: { id: string; onBack: () => void }) {
  const user = useCurrentUser();
  const router = useRouter();
  const thread = useThread(id);
  const summarize = useSummarizeThread();
  const toTask = useEmailToTask();
  const [replying, setReplying] = useState(false);
  const [reminder, setReminder] = useState<ReminderDialogState>(null);

  // A new thread clears any previous summary.
  useEffect(() => summarize.reset(), [id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Opening a conversation marks it read, in AutoLife and (with gmail.modify) in Gmail.
  const setUnread = useSetUnread();
  const isUnread = useIsUnread(id);
  const loaded = thread.isSuccess;
  useEffect(() => {
    if (loaded && isUnread()) setUnread.mutate({ id, unread: false }, { onError: (e) => console.warn("Couldn't mark as read", e) });
  }, [loaded, id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (thread.isPending) return <Skeleton className="h-96 rounded-xl" />;
  if (thread.isError)
    return (
      <div className="grid gap-3">
        <Button variant="ghost" size="sm" className="w-fit md:hidden" onClick={onBack}>
          <ArrowLeft /> Back
        </Button>
        <ErrorState
          message={
            thread.error instanceof ApiError && thread.error.code === "google_not_found"
              ? "This conversation no longer exists in Gmail."
              : errorMessage(thread.error)
          }
          onRetry={() => thread.refetch()}
        />
      </div>
    );

  const t = thread.data;
  const tz = user.profile.timezone;
  const tomorrow = addDays(todayIn(tz), 1);

  return (
    <article className="bg-card ring-hairline grid min-w-0 grid-cols-[minmax(0,1fr)] gap-4 rounded-xl p-4 ring-1 md:p-6">
      <div className="flex items-start gap-2">
        <Button variant="ghost" size="icon" className="-ml-2 size-8 shrink-0 md:hidden" onClick={onBack} aria-label="Back to list">
          <ArrowLeft />
        </Button>
        <div className="grid min-w-0 flex-1 gap-1">
          <h2 className="font-display text-2xl leading-snug break-words">{t.subject || "(no subject)"}</h2>
          {t.needs_reply && <p className="text-xs text-warning-ink">Looks like this is waiting for your reply</p>}
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="outline" onClick={() => setReplying(true)} disabled={replying}>
          <Reply /> Reply
        </Button>
        <Button
          size="sm"
          variant="ghost"
          disabled={setUnread.isPending}
          onClick={() =>
            setUnread.mutate(
              { id, unread: true },
              { onSuccess: () => onBack(), onError: (e) => toast.error(errorMessage(e)) },
            )
          }
        >
          <MailOpen /> Mark unread
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={summarize.isPending}
          onClick={() =>
            summarize.mutate({ id, refresh: !!summarize.data }, { onError: (e) => toast.error(errorMessage(e)) })
          }
        >
          {summarize.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />} {summarize.data ? "Re-summarise" : "Summarise"}
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={toTask.isPending}
          onClick={() =>
            toTask.mutate(
              { id },
              {
                onSuccess: (task) =>
                  toast.success("Task created", {
                    description: task.title,
                    action: { label: "Open", onClick: () => router.push("/tasks") },
                  }),
                onError: (e) => toast.error(errorMessage(e)),
              },
            )
          }
        >
          <ListTodo /> Create task
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={() =>
            setReminder({
              mode: "create",
              defaults: {
                title: `Follow up: ${t.subject || "email"}`.slice(0, 200),
                notes: t.gmail_url,
                day: tomorrow,
                time: "09:00",
              },
            })
          }
        >
          <AlarmClock /> Follow-up reminder
        </Button>
        <Button size="sm" variant="ghost" asChild>
          <Link
            href={`/assistant?prompt=${encodeURIComponent(
              `Read the email thread "${t.subject}" (thread id ${t.id}) and draft a reply for my approval.`,
            )}`}
          >
            <Sparkles /> Draft with assistant
          </Link>
        </Button>
        <Button size="sm" variant="ghost" asChild>
          <a href={t.gmail_url} target="_blank" rel="noreferrer noopener">
            <ExternalLink /> Gmail
          </a>
        </Button>
      </div>

      {summarize.data && (
        <div className="bg-muted/50 grid gap-1.5 rounded-lg p-3 text-sm">
          <span className="text-muted-foreground flex items-center gap-1.5 text-xs">
            <Sparkles className="size-3.5" /> AI summary{summarize.data.cached ? " (saved)" : ""}
          </span>
          <p className="whitespace-pre-line">{summarize.data.text}</p>
        </div>
      )}

      <ol className="grid gap-3">
        {t.messages.map((m, i) => (
          <MessageItem key={m.id} message={m} defaultOpen={i >= t.messages.length - 2} />
        ))}
      </ol>

      {replying && <ReplyBox thread={t} onDone={() => setReplying(false)} />}

      <ReminderDialog state={reminder} onClose={() => setReminder(null)} />
    </article>
  );
}

function MessageItem({ message: m, defaultOpen }: { message: ThreadDetail["messages"][number]; defaultOpen: boolean }) {
  const user = useCurrentUser();
  const tz = user.profile.timezone;
  const [open, setOpen] = useState(defaultOpen);
  const { day } = dateToZoned(m.date, tz);
  const when = `${relativeDay(day, todayIn(tz))} ${formatInstant(m.date, tz, user.preferences.time_format)}`;
  return (
    <li className={cn("bg-background/70 min-w-0 rounded-lg", m.is_from_me && "bg-muted/50")}>
      <button type="button" onClick={() => setOpen((o) => !o)} className="grid w-full gap-0.5 px-3 py-2.5 text-left" aria-expanded={open}>
        <span className="flex items-baseline gap-2">
          <span className="min-w-0 flex-1 truncate text-sm font-medium">
            {m.is_from_me ? "You" : m.sender.name || m.sender.email}
            {!m.is_from_me && m.sender.name && <span className="text-muted-foreground font-normal"> &lt;{m.sender.email}&gt;</span>}
          </span>
          <span className="text-muted-foreground shrink-0 text-xs">{when}</span>
        </span>
        {open ? (
          <span className="text-muted-foreground truncate text-xs">
            to {[...m.to, ...m.cc].map((a) => a.name || a.email).join(", ") || "(undisclosed)"}
          </span>
        ) : (
          <span className="text-muted-foreground truncate text-xs">{m.body.slice(0, 140)}</span>
        )}
      </button>
      {open && (
        <div className="border-hairline grid min-w-0 gap-3 border-t p-3">
          {m.html ? (
            <EmailFrame html={m.html} />
          ) : (
            <div className="text-sm leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere]">{m.body || "(no text content)"}</div>
          )}
          <Attachments message={m} />
        </div>
      )}
    </li>
  );
}

// ── replying & composing ────────────────────────────────────────────────────

type Draft = { to: string; cc: string; subject: string; body: string };

function replyDraft(t: ThreadDetail): Draft {
  const me = t.account_email.toLowerCase();
  const last = t.messages[t.messages.length - 1];
  const others = (list: { email: string }[]) => list.map((a) => a.email).filter((e) => e.toLowerCase() !== me);
  const to = last ? (last.is_from_me ? others(last.to) : [last.sender.email]) : [];
  const cc = last && !last.is_from_me ? others([...last.to, ...last.cc]).filter((e) => !to.includes(e)) : [];
  const subject = /^re:/i.test(t.subject) ? t.subject : `Re: ${t.subject}`;
  return { to: to.join(", "), cc: cc.join(", "), subject: subject.slice(0, 300), body: "" };
}

function ReplyBox({ thread, onDone }: { thread: ThreadDetail; onDone: () => void }) {
  return (
    <div className="grid gap-2 border-t pt-4">
      <span className="text-sm font-medium">Reply</span>
      <Composer initial={replyDraft(thread)} threadId={thread.id} onCancel={onDone} />
    </div>
  );
}

const splitAddresses = (s: string) =>
  s
    .split(/[,;\s]+/)
    .map((x) => x.trim())
    .filter(Boolean);

function Composer({ initial, threadId, onCancel }: { initial: Draft; threadId?: string; onCancel: () => void }) {
  const [d, setD] = useState<Draft>(initial);
  const [showCc, setShowCc] = useState(!!initial.cc);
  const [error, setError] = useState<string | null>(null);
  const send = useSendEmail();
  const set = (k: keyof Draft, v: string) => setD((x) => ({ ...x, [k]: v }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const to = splitAddresses(d.to);
    if (!to.length) return setError("Add at least one recipient.");
    if (!d.subject.trim()) return setError("Add a subject.");
    if (!d.body.trim()) return setError("Write a message.");
    try {
      await send.mutateAsync({
        to,
        cc: splitAddresses(d.cc),
        subject: d.subject.trim(),
        body: d.body,
        reply_to_thread_id: threadId ?? null,
      });
      toast.success(threadId ? "Reply sent" : "Email sent");
      onCancel();
    } catch (err) {
      const fields = err instanceof ApiError ? Object.keys(err.fieldErrors) : [];
      setError(
        fields.some((f) => f.startsWith("to") || f.startsWith("cc"))
          ? "One of the email addresses isn't valid."
          : errorMessage(err),
      );
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-2">
      <div className="flex items-center gap-2">
        <label htmlFor="em-to" className="text-muted-foreground w-14 text-sm">To</label>
        <Input id="em-to" value={d.to} onChange={(e) => set("to", e.target.value)} placeholder="name@example.com" autoComplete="off" />
        {!showCc && (
          <Button type="button" variant="ghost" size="sm" onClick={() => setShowCc(true)}>
            Cc
          </Button>
        )}
      </div>
      {showCc && (
        <div className="flex items-center gap-2">
          <label htmlFor="em-cc" className="text-muted-foreground w-14 text-sm">Cc</label>
          <Input id="em-cc" value={d.cc} onChange={(e) => set("cc", e.target.value)} autoComplete="off" />
        </div>
      )}
      <div className="flex items-center gap-2">
        <label htmlFor="em-subject" className="text-muted-foreground w-14 text-sm">Subject</label>
        <Input id="em-subject" value={d.subject} maxLength={300} onChange={(e) => set("subject", e.target.value)} />
      </div>
      <Textarea
        aria-label="Message"
        rows={8}
        maxLength={20000}
        value={d.body}
        onChange={(e) => set("body", e.target.value)}
        placeholder="Write your message…"
        autoFocus={!!threadId}
      />
      {error && <p className="text-destructive text-sm">{error}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" disabled={send.isPending}>
          {send.isPending ? <Loader2 className="animate-spin" /> : <Send />} Send
        </Button>
        <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

// ── attachments ─────────────────────────────────────────────────────────────

function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function Attachments({ message: m }: { message: EmailMessage }) {
  // Images already shown inside the HTML body aren't listed again.
  const files = m.attachments.filter((a) => !(a.inline && m.html));
  if (!files.length) return null;
  return (
    <div className="grid gap-1.5">
      <span className="text-muted-foreground flex items-center gap-1.5 text-xs">
        <Paperclip className="size-3.5" /> {files.length} attachment{files.length > 1 ? "s" : ""}
      </span>
      <ul className="flex flex-wrap gap-2">
        {files.map((a) => {
          const Icon = a.mime_type.startsWith("image/") ? FileImage : a.mime_type === "application/pdf" ? FileText : FileIcon;
          return (
            <li key={a.part_id} className="max-w-full">
              <a
                href={`/api/v1/email/messages/${m.id}/attachments/${encodeURIComponent(a.part_id)}`}
                download={a.filename}
                className="hover:bg-muted/60 ring-hairline flex max-w-72 items-center gap-2 rounded-lg px-3 py-2 text-sm ring-1 transition-colors"
                title={`Download ${a.filename}`}
              >
                <Icon className="text-muted-foreground size-4 shrink-0" />
                <span className="min-w-0 truncate">{a.filename}</span>
                <span className="text-muted-foreground shrink-0 text-xs">{fileSize(a.size)}</span>
                <Download className="text-muted-foreground size-3.5 shrink-0" />
              </a>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

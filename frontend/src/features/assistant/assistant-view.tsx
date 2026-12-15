"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  ArrowUp,
  Bot,
  CircleAlert,
  History,
  Loader2,
  MessageSquarePlus,
  MoreHorizontal,
  Pencil,
  Search,
  Square,
  Trash2, ArrowUpRight } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { EmptyState, ErrorState } from "@/components/common/empty-state";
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
import Link from "next/link";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useDebounced } from "@/hooks/use-debounced";
import { ApiError, apiStream } from "@/lib/api";
import { formatInstant } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { Approval, ChatMessage, ConversationDetail, ToolExecution } from "@/types";
import {
  assistantKeys,
  useAssistantStatus,
  useConversation,
  useConversations,
  useCreateConversation,
  useDeleteConversation,
  useRenameConversation,
} from "./api";
import { ApprovalCard } from "./approval-card";
import { ToolChip } from "./tool-chip";

const SUGGESTIONS = [
  "Plan my day around my existing meetings",
  "What's on my plate this week?",
  "Remind me to pay my electricity bill on the 15th",
  "Summarise what I accomplished this week",
  "Find a free hour tomorrow for the gym",
  "Create a 30-day plan to learn machine learning",
];

/** What the current request has streamed so far (cleared once the server copy is loaded). */
type Live = {
  userText: string;
  messages: { id: string | null; text: string; status: string }[];
  executions: ToolExecution[];
  approvals: Approval[];
  pendingTools: string[];
  error: { code: string; message: string } | null;
  running: boolean;
};

const emptyLive = (userText: string): Live => ({
  userText,
  messages: [],
  executions: [],
  approvals: [],
  pendingTools: [],
  error: null,
  running: true,
});

export function AssistantView() {
  const status = useAssistantStatus();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const conversationId = params.get("c");
  const prompt = params.get("prompt");
  // The first message of a new conversation outlives the pane remount that follows its creation.
  const firstMessage = useRef<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);

  const setConversation = (id: string | null) => {
    const p = new URLSearchParams(params);
    p.delete("prompt");
    if (id) p.set("c", id);
    else p.delete("c");
    router.replace(`${pathname}${p.size ? `?${p}` : ""}`, { scroll: false });
  };

  if (status.isPending) {
    return (
      <div className="grid h-[calc(100dvh-3rem)] place-items-center md:h-dvh">
        <Loader2 className="text-muted-foreground size-5 animate-spin" />
      </div>
    );
  }
  if (status.isError) {
    return <ErrorState message={errorMessage(status.error)} onRetry={() => status.refetch()} />;
  }

  return (
    <div className="grid h-[calc(100dvh-3rem)] grid-rows-[auto_1fr] md:h-dvh md:grid-cols-[16rem_1fr] md:grid-rows-1">
      <div className="flex items-center justify-between border-b px-3 py-1.5 md:hidden">
        <Button variant="ghost" size="sm" onClick={() => setHistoryOpen(true)}>
          <History /> Conversations
        </Button>
        <Button variant="ghost" size="sm" onClick={() => setConversation(null)}>
          <MessageSquarePlus /> New
        </Button>
      </div>
      <Sheet open={historyOpen} onOpenChange={setHistoryOpen}>
        <SheetContent side="left" className="w-72 p-0">
          <SheetTitle className="sr-only">Conversations</SheetTitle>
          <ConversationList
            className="flex h-full border-r-0 pt-8"
            activeId={conversationId}
            onSelect={(id) => {
              setHistoryOpen(false);
              setConversation(id);
            }}
          />
        </SheetContent>
      </Sheet>
      <ConversationList className="hidden md:flex" activeId={conversationId} onSelect={setConversation} />
      {status.data.configured ? (
        <ChatPane
          key={conversationId ?? "new"}
          conversationId={conversationId}
          initialPrompt={prompt}
          firstMessage={firstMessage}
          onCreated={setConversation}
          model={status.data.model}
        />
      ) : (
        <NotConfigured message={status.data.message} />
      )}
    </div>
  );
}

function NotConfigured({ message }: { message: string }) {
  return (
    <div className="grid place-items-center p-6">
      <div className="grid max-w-md gap-4">
        <EmptyState
          icon={Bot}
          title="Connect a model to use the assistant"
          description={message}
          className="py-0"
        />
        <div className="grid justify-items-center gap-2 text-center">
          <Button asChild size="sm">
            <Link href="/settings?tab=ai">Connect a model</Link>
          </Button>
          <p className="text-muted-foreground text-xs">
            Use Ollama on your computer for free, or your own OpenAI, Claude or Gemini key. Everything else in AutoLife
            works without a model.
          </p>
        </div>
      </div>
    </div>
  );
}

// ── conversation list ─────────────────────────────────────────────────────────

function ConversationList({
  activeId,
  onSelect,
  className,
}: {
  activeId: string | null;
  onSelect: (id: string | null) => void;
  className?: string;
}) {
  const [q, setQ] = useState("");
  const debounced = useDebounced(q.trim(), 250);
  const list = useConversations(debounced);
  const rename = useRenameConversation();
  const remove = useDeleteConversation();
  const [renaming, setRenaming] = useState<{ id: string; title: string } | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);

  return (
    <aside className={cn("min-h-0 flex-col border-r", className)}>
      <div className="grid gap-2 p-3">
        <Button variant="outline" className="justify-start" onClick={() => onSelect(null)}>
          <MessageSquarePlus /> New conversation
        </Button>
        <div className="relative">
          <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search conversations" aria-label="Search conversations" className="pl-8" />
        </div>
      </div>
      <nav aria-label="Conversations" className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {list.isPending ? (
          <div className="grid gap-1.5 px-1">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-8" />
            ))}
          </div>
        ) : list.isError ? (
          <p className="text-destructive px-2 text-xs">{errorMessage(list.error)}</p>
        ) : list.data.length === 0 ? (
          <p className="text-muted-foreground px-2 py-4 text-center text-xs">
            {debounced ? "No conversations match." : "No conversations yet."}
          </p>
        ) : (
          list.data.map((c) => (
            <div
              key={c.id}
              className={cn(
                "group hover:bg-muted/60 relative flex items-center rounded-lg transition-colors",
                activeId === c.id && "bg-muted before:bg-brand before:absolute before:inset-y-2 before:-left-1 before:w-0.5 before:rounded-full",
              )}
            >
              {renaming?.id === c.id ? (
                <form
                  className="flex-1 p-1"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    const title = renaming.title.trim();
                    if (title) {
                      try {
                        await rename.mutateAsync({ id: c.id, title });
                      } catch (err) {
                        toast.error(errorMessage(err));
                      }
                    }
                    setRenaming(null);
                  }}
                >
                  <Input
                    autoFocus
                    value={renaming.title}
                    onChange={(e) => setRenaming({ id: c.id, title: e.target.value })}
                    onBlur={() => setRenaming(null)}
                    onKeyDown={(e) => e.key === "Escape" && setRenaming(null)}
                    className="h-7 text-sm"
                    aria-label="Conversation title"
                  />
                </form>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() => onSelect(c.id)}
                    aria-current={activeId === c.id ? "page" : undefined}
                    className="min-w-0 flex-1 truncate px-2.5 py-1.5 text-left text-sm"
                  >
                    {c.title}
                  </button>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="size-7 focus-visible:opacity-100 data-[state=open]:opacity-100 md:opacity-0 md:group-hover:opacity-100"
                        aria-label={`Options for ${c.title}`}
                      >
                        <MoreHorizontal />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem onSelect={() => setRenaming({ id: c.id, title: c.title })}>
                        <Pencil /> Rename
                      </DropdownMenuItem>
                      <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(c.id)}>
                        <Trash2 /> Delete
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </>
              )}
            </div>
          ))
        )}
      </nav>
      <AlertDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              The messages are permanently deleted. Tasks, events and other changes it made stay. Pending approvals from it are cancelled.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={async () => {
                const id = deleting;
                setDeleting(null);
                if (!id) return;
                try {
                  await remove.mutateAsync(id);
                  if (id === activeId) onSelect(null);
                } catch (err) {
                  toast.error(errorMessage(err));
                }
              }}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </aside>
  );
}

// ── chat ──────────────────────────────────────────────────────────────────────

function ChatPane({
  conversationId,
  initialPrompt,
  firstMessage,
  onCreated,
  model,
}: {
  conversationId: string | null;
  initialPrompt: string | null;
  firstMessage: React.RefObject<string | null>;
  onCreated: (id: string) => void;
  model: string | null;
}) {
  const user = useCurrentUser();
  const qc = useQueryClient();
  const detail = useConversation(conversationId);
  const create = useCreateConversation();
  const [draft, setDraft] = useState("");
  const [live, setLive] = useState<Live | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const started = useRef(false);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: live?.running ? "auto" : "smooth" });
  }, [detail.data, live]);

  useEffect(() => () => abortRef.current?.abort(), []);

  async function send(text: string) {
    const content = text.trim();
    if (!content || live?.running) return;
    setDraft("");
    let id = conversationId;
    if (!id) {
      try {
        id = (await create.mutateAsync()).id;
      } catch (err) {
        toast.error(errorMessage(err));
        setDraft(content);
        return;
      }
      firstMessage.current = content;
      onCreated(id);
      return; // the remounted pane (keyed by id) sends it
    }
    await stream(id, content);
  }

  async function stream(id: string, content: string) {
    const controller = new AbortController();
    abortRef.current = controller;
    setLive(emptyLive(content));
    const update = (fn: (l: Live) => Live) => setLive((l) => (l ? fn(l) : l));
    try {
      await apiStream(
        `/assistant/conversations/${id}/messages`,
        { content },
        ({ event, data }) => {
          const d = data as Record<string, unknown>;
          switch (event) {
            case "assistant_start":
              update((l) => ({ ...l, messages: [...l.messages, { id: null, text: "", status: "streaming" }] }));
              break;
            case "text":
              update((l) => {
                const msgs = [...l.messages];
                const last = msgs[msgs.length - 1];
                if (last) msgs[msgs.length - 1] = { ...last, text: last.text + (d.text as string) };
                return { ...l, messages: msgs };
              });
              break;
            case "reset":
              update((l) => ({ ...l, messages: l.messages.slice(0, -1) }));
              break;
            case "assistant_message": {
              const m = d as unknown as ChatMessage;
              update((l) => {
                const msgs = [...l.messages];
                msgs[msgs.length - 1] = { id: m.id, text: m.text, status: m.status };
                return { ...l, messages: msgs };
              });
              break;
            }
            case "tool_start":
              update((l) => ({ ...l, pendingTools: [...l.pendingTools, d.tool_name as string] }));
              break;
            case "tool": {
              const execution = d.execution as ToolExecution;
              const approval = d.approval as Approval | null;
              update((l) => ({
                ...l,
                pendingTools: l.pendingTools.slice(1),
                executions: [...l.executions, execution],
                approvals: approval ? [...l.approvals, approval] : l.approvals,
              }));
              break;
            }
            case "error":
              update((l) => ({ ...l, error: d as Live["error"] }));
              break;
          }
        },
        controller.signal,
      );
    } catch (err) {
      if (!controller.signal.aborted) {
        const message =
          err instanceof ApiError
            ? err.message
            : "The connection to the assistant was interrupted. Anything it finished is saved below.";
        console.error("assistant stream failed", err);
        update((l) => ({ ...l, error: { code: "request_failed", message } }));
      }
    } finally {
      abortRef.current = null;
      // Writes may have changed tasks, reminders, calendar…; refresh from the server.
      await qc.invalidateQueries({ queryKey: assistantKeys.conversation(id) });
      void qc.invalidateQueries({
        predicate: (q) => q.queryKey[0] !== "assistant" || q.queryKey[1] === "conversations",
      });
      setLive((l) => (l ? (l.error ? { ...l, running: false } : null) : l));
      inputRef.current?.focus();
    }
  }

  // On mount: send the message that created this conversation, or a prompt handed over in the URL.
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const first = firstMessage.current;
    firstMessage.current = null;
    queueMicrotask(() => {
      if (conversationId && first) void stream(conversationId, first);
      else if (!conversationId && initialPrompt) void send(initialPrompt);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const data = detail.data;
  const messages = data?.messages ?? [];
  const empty = !conversationId && !live;

  return (
    <section className="flex min-h-0 flex-col" aria-label="Conversation">
      <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto grid w-full max-w-3xl gap-6 px-5 py-8">
          {empty ? (
            <Welcome name={user.profile.display_name} onPick={(s) => send(s)} />
          ) : conversationId && detail.isPending ? (
            <div className="grid gap-4">
              <Skeleton className="ml-auto h-10 w-1/2" />
              <Skeleton className="h-24 w-3/4" />
            </div>
          ) : detail.isError ? (
            <ErrorState message={errorMessage(detail.error)} onRetry={() => detail.refetch()} />
          ) : (
            <>
              {data && <Transcript detail={data} timezone={user.profile.timezone} timeFormat={user.preferences.time_format} />}
              {live && <LiveTurn live={live} hideUser={messages.some((m) => m.role === "user" && m.text === live.userText && !live.running)} />}
            </>
          )}
        </div>
      </div>

      <div className="bg-canvas rule-t px-5 py-3">
        <form
          className="mx-auto grid w-full max-w-3xl gap-1.5"
          onSubmit={(e) => {
            e.preventDefault();
            void send(draft);
          }}
        >
          <div className="bg-card ring-hairline focus-within:ring-ring flex items-end gap-2 rounded-2xl p-2 ring-1 transition-shadow focus-within:ring-2">
            <Textarea
              ref={inputRef}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  void send(draft);
                }
              }}
              placeholder="Ask anything, or tell me what to do…"
              aria-label="Message the assistant"
              rows={1}
              maxLength={8000}
              className="max-h-48 min-h-9 resize-none border-0 bg-transparent shadow-none focus-visible:ring-0 dark:bg-transparent"
              autoFocus
            />
            {live?.running ? (
              <Button type="button" size="icon" variant="outline" aria-label="Stop" onClick={() => abortRef.current?.abort()}>
                <Square className="fill-current" />
              </Button>
            ) : (
              <Button type="submit" size="icon" aria-label="Send" disabled={!draft.trim() || create.isPending}>
                <ArrowUp />
              </Button>
            )}
          </div>
          <p className="text-muted-foreground text-center text-xs">
            Changes that matter wait for your approval. The assistant can make mistakes.
            {model && <span className="ml-1">Model: {model}.</span>}
          </p>
        </form>
      </div>
    </section>
  );
}

function Welcome({ name, onPick }: { name: string; onPick: (s: string) => void }) {
  return (
    <div className="grid gap-8 pt-[10vh]">
      <div className="grid gap-3">
        <h1 className="font-display text-4xl">How can I help, {name.split(" ")[0]}?</h1>
        <p className="text-muted-foreground max-w-lg leading-relaxed">
          I can see your tasks, calendar, reminders, journal and goals, and act on them with your approval.
        </p>
      </div>
      <ul aria-label="Suggestions" className="rule-t grid">
        {SUGGESTIONS.map((s) => (
          <li key={s} className="rule-b">
            <button
              type="button"
              onClick={() => onPick(s)}
              className="group hover:bg-muted/50 flex w-full items-center justify-between gap-4 rounded-lg px-2 py-3.5 text-left transition-colors"
            >
              <span className="font-display text-lg leading-snug">“{s}”</span>
              <ArrowUpRight aria-hidden className="text-muted-foreground group-hover:text-foreground size-4 shrink-0 transition-colors" />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="bg-secondary text-secondary-foreground ml-auto max-w-[85%] rounded-2xl rounded-br-md px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap">
      {text}
    </div>
  );
}

function AssistantText({ text }: { text: string }) {
  if (!text.trim()) return null;
  return (
    <div className="markdown text-sm leading-relaxed">
      <Markdown remarkPlugins={[remarkGfm]}>{text}</Markdown>
    </div>
  );
}

function Transcript({ detail, timezone, timeFormat }: { detail: ConversationDetail; timezone: string; timeFormat: string }) {
  const byMessage = useMemo(() => {
    const m = new Map<string, ToolExecution[]>();
    for (const e of detail.tool_executions) {
      if (e.message_id) m.set(e.message_id, [...(m.get(e.message_id) ?? []), e]);
    }
    return m;
  }, [detail.tool_executions]);
  const approvals = useMemo(() => new Map(detail.approvals.map((a) => [a.id, a])), [detail.approvals]);

  return detail.messages.map((m) => {
    if (m.role === "user") return <UserBubble key={m.id} text={m.text} />;
    if (m.role === "event") {
      return (
        <p key={m.id} className="text-muted-foreground text-center text-xs">
          {m.text} <span>at {formatInstant(m.created_at, timezone, timeFormat, { hour: "numeric", minute: "2-digit" })}</span>
        </p>
      );
    }
    const execs = byMessage.get(m.id) ?? [];
    const chips = execs.filter((e) => !e.approval_id);
    return (
      <div key={m.id} className="grid gap-3">
        <AssistantText text={m.text} />
        {m.status === "refused" && <Notice message="The model declined to answer this." />}
        {m.status === "truncated" && <Notice message="This reply hit the length limit." />}
        {chips.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {chips.map((e) => (
              <ToolChip key={e.id} execution={e} />
            ))}
          </div>
        )}
        {execs
          .map((e) => (e.approval_id ? approvals.get(e.approval_id) : undefined))
          .filter((a): a is Approval => !!a)
          .map((a) => (
            <ApprovalCard key={a.id} approval={a} />
          ))}
      </div>
    );
  });
}

function LiveTurn({ live, hideUser }: { live: Live; hideUser: boolean }) {
  return (
    <>
      {!hideUser && live.running && <UserBubble text={live.userText} />}
      {live.running &&
        live.messages.map((m, i) => {
          const execs = m.id ? live.executions.filter((e) => e.message_id === m.id) : [];
          const chips = execs.filter((e) => !e.approval_id);
          const isLast = i === live.messages.length - 1;
          return (
            <div key={i} className="grid gap-3">
              <AssistantText text={m.text} />
              {(chips.length > 0 || (isLast && live.pendingTools.length > 0)) && (
                <div className="flex flex-wrap gap-1.5">
                  {chips.map((e) => (
                    <ToolChip key={e.id} execution={e} />
                  ))}
                  {isLast && live.pendingTools.map((t, j) => <ToolChip key={`p${j}`} pending={t} />)}
                </div>
              )}
              {execs
                .map((e) => live.approvals.find((a) => a.id === e.approval_id))
                .filter((a): a is Approval => !!a)
                .map((a) => (
                  <ApprovalCard key={a.id} approval={a} />
                ))}
            </div>
          );
        })}
      {live.running && (live.messages.length === 0 || (!live.messages.at(-1)?.text && live.pendingTools.length === 0)) && (
        <div className="text-muted-foreground flex items-center gap-2 text-sm">
          <Loader2 className="size-4 animate-spin" /> Thinking…
        </div>
      )}
      {live.error && <Notice message={live.error.message} />}
    </>
  );
}

function Notice({ message }: { message: string }) {
  return (
    <div role="alert" className="border-destructive/30 bg-destructive/5 text-destructive flex items-start gap-2 rounded-lg border px-3 py-2 text-sm">
      <CircleAlert className="mt-0.5 size-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

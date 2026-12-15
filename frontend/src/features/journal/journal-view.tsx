"use client";

import { ArrowLeft, Flame, NotebookPen, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { EmptyState, ErrorState } from "@/components/common/empty-state";
import { Page, PageHeader } from "@/components/common/page";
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
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useDebounced } from "@/hooks/use-debounced";
import { formatDay, relativeDay, todayIn } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { JournalEntry } from "@/types";
import { useDeleteEntry, useJournal, useJournalEntry, useJournalStats, useJournalTags } from "./api";
import { EntryEditor } from "./entry-editor";
import { MOODS, MoodIcon } from "./mood";

const preview = (e: JournalEntry) =>
  e.content.replace(/[#>*_`~\-[\]()!]/g, "").replace(/\s+/g, " ").trim().slice(0, 140);

export function JournalView() {
  const user = useCurrentUser();
  const today = todayIn(user.profile.timezone);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const selectedId = params.get("entry");
  const mode = params.get("mode"); // "new" | "edit" | null
  const [q, setQ] = useState("");
  const [tag, setTag] = useState("");
  const debouncedQ = useDebounced(q.trim(), 250);
  const list = useJournal({ q: debouncedQ, tag });
  const tags = useJournalTags();
  const stats = useJournalStats();
  const selected = useJournalEntry(selectedId);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const remove = useDeleteEntry();

  const nav = (next: Record<string, string | null>) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(next)) {
      if (v) p.set(k, v);
      else p.delete(k);
    }
    router.replace(`${pathname}${p.size ? `?${p}` : ""}`, { scroll: false });
  };

  const groups = useMemo(() => {
    const out = new Map<string, JournalEntry[]>();
    for (const e of list.data?.items ?? []) {
      const k = e.entry_date.slice(0, 7);
      out.set(k, [...(out.get(k) ?? []), e]);
    }
    return [...out.entries()];
  }, [list.data]);

  const showingDetail = mode === "new" || !!selectedId;
  const wroteToday = list.data?.items.some((e) => e.entry_date === today);

  async function doDelete() {
    if (!selectedId) return;
    try {
      await remove.mutateAsync(selectedId);
      toast.success("Entry deleted");
      nav({ entry: null, mode: null });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <Page className="max-w-6xl">
      <PageHeader
        title="Journal"
        actions={
          <Button onClick={() => nav({ entry: null, mode: "new" })}>
            <Plus /> New entry
          </Button>
        }
      />

      {stats.data && stats.data.total_entries > 0 && (
        <div className="mb-6 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm">
          <span className="flex items-center gap-1.5">
            <Flame className={cn("size-4", stats.data.streak_days ? "text-warning" : "text-muted-foreground")} />
            <span className="font-medium tabular-nums">{stats.data.streak_days}</span>
            <span className="text-muted-foreground">day streak</span>
          </span>
          <span>
            <span className="font-medium tabular-nums">{stats.data.total_entries}</span>{" "}
            <span className="text-muted-foreground">{stats.data.total_entries === 1 ? "entry" : "entries"}</span>
          </span>
          {stats.data.mood_by_day.length > 1 && <MoodTrend points={stats.data.mood_by_day} />}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[19rem_1fr]">
        <aside className={cn("grid content-start gap-3", showingDetail && "hidden lg:grid")}>
          <div className="relative">
            <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search entries" aria-label="Search journal" className="pl-8" />
          </div>
          {!!tags.data?.length && (
            <div className="flex flex-wrap gap-1">
              {tags.data.map((t) => (
                <button
                  key={t}
                  type="button"
                  aria-pressed={tag === t}
                  onClick={() => setTag(tag === t ? "" : t)}
                  className={cn(
                    "rounded-full border px-2 py-0.5 text-xs transition-colors",
                    tag === t ? "bg-primary text-primary-foreground border-transparent" : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  #{t}
                </button>
              ))}
            </div>
          )}
          {list.isPending ? (
            <div className="grid gap-2">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-16" />
              ))}
            </div>
          ) : list.isError ? (
            <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} />
          ) : list.data.items.length === 0 ? (
            debouncedQ || tag ? (
              <p className="text-muted-foreground px-1 py-6 text-center text-sm">No entries match.</p>
            ) : null
          ) : (
            groups.map(([month, entries]) => (
              <section key={month} className="stagger grid gap-0.5">
                <h2 className="text-muted-foreground px-2 pt-2 pb-1 text-xs font-medium">
                  {formatDay(`${month}-01`, { month: "long", year: "numeric" })}
                </h2>
                {entries.map((e) => (
                  <button
                    key={e.id}
                    type="button"
                    onClick={() => nav({ entry: e.id, mode: null })}
                    aria-current={selectedId === e.id ? "true" : undefined}
                    className={cn(
                      "hover:bg-muted/60 grid gap-0.5 rounded-lg px-2.5 py-2 text-left transition-colors",
                      selectedId === e.id && "bg-muted",
                    )}
                  >
                    <span className="text-muted-foreground flex items-center gap-1.5 text-xs">
                      {relativeDay(e.entry_date, today)}
                      <MoodIcon mood={e.mood} />
                    </span>
                    <span className="truncate text-sm font-medium">{e.title || preview(e).slice(0, 60) || "Untitled"}</span>
                    {e.title && <span className="text-muted-foreground line-clamp-2 text-xs">{preview(e)}</span>}
                  </button>
                ))}
              </section>
            ))
          )}
        </aside>

        <main className={cn(!showingDetail && "hidden lg:block")}>
          {showingDetail && (
            <Button variant="ghost" size="sm" className="mb-3 lg:hidden" onClick={() => nav({ entry: null, mode: null })}>
              <ArrowLeft /> All entries
            </Button>
          )}
          {mode === "new" ? (
            <EntryEditor key="new" entry={null} onSaved={(e) => nav({ entry: e.id, mode: null })} onCancel={() => nav({ mode: null })} />
          ) : selectedId ? (
            selected.isPending ? (
              <div className="grid gap-3">
                <Skeleton className="h-5 w-32" />
                <Skeleton className="h-7 w-2/3" />
                <Skeleton className="h-40" />
              </div>
            ) : selected.isError ? (
              <ErrorState message={errorMessage(selected.error)} />
            ) : mode === "edit" ? (
              <EntryEditor key={selected.data.id} entry={selected.data} onSaved={() => nav({ mode: null })} onCancel={() => nav({ mode: null })} />
            ) : (
              <article className="grid gap-4">
                <header className="flex items-start justify-between gap-4">
                  <div className="grid gap-1">
                    <p className="text-muted-foreground flex items-center gap-2 text-sm">
                      {formatDay(selected.data.entry_date, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
                      {selected.data.mood && (
                        <span className="flex items-center gap-1">
                          <MoodIcon mood={selected.data.mood} /> {MOODS[selected.data.mood - 1]?.label}
                        </span>
                      )}
                    </p>
                    {selected.data.title && <h2 className="font-display text-3xl">{selected.data.title}</h2>}
                  </div>
                  <div className="flex gap-1">
                    <Button variant="ghost" size="icon-sm" aria-label="Edit entry" onClick={() => nav({ mode: "edit" })}>
                      <Pencil />
                    </Button>
                    <Button variant="ghost" size="icon-sm" aria-label="Delete entry" onClick={() => setConfirmDelete(true)}>
                      <Trash2 />
                    </Button>
                  </div>
                </header>
                <div className="markdown">
                  <Markdown remarkPlugins={[remarkGfm]}>{selected.data.content}</Markdown>
                </div>
                {!!selected.data.tags.length && (
                  <p className="text-muted-foreground flex flex-wrap gap-2 text-xs">
                    {selected.data.tags.map((t) => (
                      <span key={t}>#{t}</span>
                    ))}
                  </p>
                )}
              </article>
            )
          ) : (
            <EmptyState
              icon={NotebookPen}
              figure={list.data?.total ? undefined : "basket"}
              title={wroteToday ? "You've written today" : "Nothing written today"}
              description={
                list.data?.total
                  ? "Pick an entry to read it, or start a new one."
                  : "A few lines a day adds up. Your entries stay private to you."
              }
              action={
                <Button variant="outline" onClick={() => nav({ entry: null, mode: "new" })}>
                  <Plus /> {wroteToday ? "New entry" : "Write today's entry"}
                </Button>
              }
              className="rounded-xl"
            />
          )}
        </main>
      </div>

      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this entry?</AlertDialogTitle>
            <AlertDialogDescription>It will be removed from your journal and search.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={doDelete}>
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Page>
  );
}

function MoodTrend({ points }: { points: { date: string; mood: number }[] }) {
  const avg = points.reduce((s, p) => s + p.mood, 0) / points.length;
  return (
    <span className="flex items-center gap-2" title="Average mood per day, last 30 days">
      <span className="flex h-5 items-end gap-px" aria-hidden>
        {points.slice(-30).map((p) => (
          <span key={p.date} className="bg-foreground/50 w-1 rounded-sm" style={{ height: `${(p.mood / 5) * 100}%` }} />
        ))}
      </span>
      <span className="text-muted-foreground">
        mood averaging <span className="text-foreground font-medium">{MOODS[Math.round(avg) - 1]?.label.toLowerCase()}</span>
      </span>
    </span>
  );
}

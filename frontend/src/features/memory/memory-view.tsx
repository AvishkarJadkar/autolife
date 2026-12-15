"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Brain, Check, Pencil, Plus, Search, Sparkles, Trash2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { EmptyState, ErrorState } from "@/components/common/empty-state";
import { Page, PageHeader } from "@/components/common/page";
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
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useDebounced } from "@/hooks/use-debounced";
import { api } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { Memory, MemoryCreate, MemoryKind, MemoryList, MemoryUpdate } from "@/types";

const KINDS: { value: MemoryKind; label: string }[] = [
  { value: "person", label: "Person" },
  { value: "project", label: "Project" },
  { value: "preference", label: "Preference" },
  { value: "goal", label: "Goal" },
  { value: "date", label: "Date" },
  { value: "commitment", label: "Commitment" },
  { value: "fact", label: "Fact" },
];
const kindLabel = (k: string) => KINDS.find((x) => x.value === k)?.label ?? k;

function useMemories(q: string, kind: string) {
  const p = new URLSearchParams();
  if (q) p.set("q", q);
  if (kind) p.set("kind", kind);
  return useQuery({
    queryKey: ["memories", q, kind],
    queryFn: () => api<MemoryList>(`/memories${p.size ? `?${p}` : ""}`),
  });
}

function useMemoryMutation<V>(fn: (v: V) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: fn, onSettled: () => qc.invalidateQueries({ queryKey: ["memories"] }) });
}

export function MemoryView() {
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const debounced = useDebounced(q.trim(), 250);
  const list = useMemories(debounced, kind);
  const create = useMemoryMutation((body: MemoryCreate) => api<Memory>("/memories", { method: "POST", body }));
  const confirm = useMemoryMutation((id: string) => api<Memory>(`/memories/${id}/confirm`, { method: "POST" }));
  const remove = useMemoryMutation((id: string) => api(`/memories/${id}`, { method: "DELETE" }));
  const clear = useMemoryMutation(() => api("/memories", { method: "DELETE" }));
  const [adding, setAdding] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);

  const items = list.data?.items ?? [];
  const proposed = items.filter((m) => m.status === "proposed");
  const active = items.filter((m) => m.status === "active");
  const filtering = !!debounced || !!kind;

  const run = async (p: Promise<unknown>, ok?: string) => {
    try {
      await p;
      if (ok) toast.success(ok);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <Page>
      <PageHeader
        title="Memory"
        description="What your assistant remembers about you. Only what you confirm is used, and everything can be edited or deleted."
        actions={
          <Button onClick={() => setAdding(true)}>
            <Plus /> Add memory
          </Button>
        }
      />

      {adding && (
        <MemoryForm
          onCancel={() => setAdding(false)}
          onSave={async (body) => {
            await create.mutateAsync(body as MemoryCreate);
            setAdding(false);
            toast.success("Saved to memory");
          }}
        />
      )}

      {proposed.length > 0 && (
        <section className="mb-8 grid gap-2" aria-labelledby="suggested">
          <h2 id="suggested" className="flex items-center gap-1.5 text-sm font-medium">
            <Sparkles className="text-warning-ink size-4" /> Suggested by the assistant
          </h2>
          <p className="text-muted-foreground text-xs">These are not used until you keep them.</p>
          <ul className="grid gap-2">
            {proposed.map((m) => (
              <li key={m.id} className="bg-warning/8 ring-warning/30 flex items-center gap-3 rounded-xl px-4 py-3 ring-1">
                <div className="min-w-0 flex-1">
                  <p className="text-sm">{m.content}</p>
                  <p className="text-muted-foreground text-xs">{kindLabel(m.kind)}</p>
                </div>
                <Button size="sm" variant="outline" onClick={() => run(confirm.mutateAsync(m.id), "Kept")}>
                  <Check /> Keep
                </Button>
                <Button size="sm" variant="ghost" aria-label="Dismiss suggestion" onClick={() => run(remove.mutateAsync(m.id))}>
                  <X />
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-48 flex-1">
          <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search memories" aria-label="Search memories" className="pl-8" />
        </div>
        <Select value={kind || "all"} onValueChange={(v) => setKind(v === "all" ? "" : v)}>
          <SelectTrigger className="w-40" aria-label="Filter by type">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All types</SelectItem>
            {KINDS.map((k) => (
              <SelectItem key={k.value} value={k.value}>
                {k.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {list.isPending ? (
        <div className="grid gap-2">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-14" />
          ))}
        </div>
      ) : list.isError ? (
        <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} />
      ) : active.length === 0 ? (
        filtering ? (
          <p className="text-muted-foreground py-10 text-center text-sm">No memories match.</p>
        ) : (
          <EmptyState
            icon={Brain}
            figure="drawer"
            title="Nothing remembered yet"
            description="Tell the assistant “remember that…”, or add something yourself: people, projects, preferences, important dates."
          />
        )
      ) : (
        <ul className="stagger bg-card ring-hairline divide-hairline divide-y rounded-xl ring-1">
          {active.map((m) => (
            <MemoryRow key={m.id} memory={m} onDelete={() => run(remove.mutateAsync(m.id), "Forgotten")} />
          ))}
        </ul>
      )}

      {active.length > 0 && !filtering && (
        <div className="mt-8 flex justify-end">
          <Button variant="ghost" size="sm" className="text-destructive" onClick={() => setConfirmClear(true)}>
            <Trash2 /> Forget everything
          </Button>
        </div>
      )}

      <AlertDialog open={confirmClear} onOpenChange={setConfirmClear}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Forget everything?</AlertDialogTitle>
            <AlertDialogDescription>
              All memories and suggestions are permanently deleted. This can&apos;t be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={() => run(clear.mutateAsync(undefined), "Memory cleared")}>
              Forget everything
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Page>
  );
}

function MemoryRow({ memory, onDelete }: { memory: Memory; onDelete: () => void }) {
  const [editing, setEditing] = useState(false);
  const update = useMemoryMutation((body: MemoryUpdate) => api<Memory>(`/memories/${memory.id}`, { method: "PATCH", body }));
  if (editing) {
    return (
      <li className="p-3">
        <MemoryForm
          initial={memory}
          onCancel={() => setEditing(false)}
          onSave={async (body) => {
            await update.mutateAsync(body);
            setEditing(false);
          }}
        />
      </li>
    );
  }
  return (
    <li className="group flex items-start gap-3 px-4 py-3">
      <span className="text-muted-foreground bg-muted mt-0.5 shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium">
        {kindLabel(memory.kind)}
      </span>
      <p className="min-w-0 flex-1 text-sm">{memory.content}</p>
      <div className="flex shrink-0 gap-0.5 transition-opacity focus-within:opacity-100 md:opacity-0 md:group-hover:opacity-100">
        <Button size="icon" variant="ghost" className="size-7" aria-label="Edit memory" onClick={() => setEditing(true)}>
          <Pencil />
        </Button>
        <Button size="icon" variant="ghost" className="size-7" aria-label="Delete memory" onClick={onDelete}>
          <Trash2 />
        </Button>
      </div>
    </li>
  );
}

function MemoryForm({
  initial,
  onSave,
  onCancel,
}: {
  initial?: Memory;
  onSave: (body: MemoryUpdate) => Promise<void>;
  onCancel: () => void;
}) {
  const [content, setContent] = useState(initial?.content ?? "");
  const [kind, setKind] = useState<MemoryKind>((initial?.kind as MemoryKind) ?? "fact");
  const [saving, setSaving] = useState(false);
  return (
    <form
      className={cn("grid gap-2", !initial && "bg-card mb-6 rounded-xl border p-4")}
      onSubmit={async (e) => {
        e.preventDefault();
        if (!content.trim()) return;
        setSaving(true);
        try {
          await onSave({ content: content.trim(), kind });
        } catch (err) {
          toast.error(errorMessage(err));
        } finally {
          setSaving(false);
        }
      }}
    >
      <div className="flex flex-wrap gap-2">
        <Input
          autoFocus
          value={content}
          onChange={(e) => setContent(e.target.value)}
          maxLength={1000}
          placeholder="e.g. Rahul is my manager; prefers updates on Mondays"
          aria-label="Memory"
          className="min-w-60 flex-1"
        />
        <Select value={kind} onValueChange={(v) => setKind(v as MemoryKind)}>
          <SelectTrigger className="w-36" aria-label="Type">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {KINDS.map((k) => (
              <SelectItem key={k.value} value={k.value}>
                {k.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" size="sm" disabled={saving || !content.trim()}>
          Save
        </Button>
      </div>
    </form>
  );
}

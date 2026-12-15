"use client";

import { Mic, MicOff } from "lucide-react";
import { useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import { DatePicker } from "@/components/common/date-picker";
import { FormError } from "@/components/common/field";
import { useCurrentUser } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useSpeechToText } from "@/hooks/use-speech";
import { todayIn } from "@/lib/dates";
import { errorMessage } from "@/lib/errors";
import type { JournalEntry } from "@/types";
import { useCreateEntry, useUpdateEntry } from "./api";
import { MoodPicker } from "./mood";

export function EntryEditor({
  entry,
  onSaved,
  onCancel,
}: {
  entry: JournalEntry | null;
  onSaved: (e: JournalEntry) => void;
  onCancel: () => void;
}) {
  const user = useCurrentUser();
  const today = todayIn(user.profile.timezone);
  const [title, setTitle] = useState(entry?.title ?? "");
  const [content, setContent] = useState(entry?.content ?? "");
  const [day, setDay] = useState(entry?.entry_date ?? today);
  const [mood, setMood] = useState<number | null>(entry?.mood ?? null);
  const [tags, setTags] = useState(entry?.tags.join(", ") ?? "");
  const [tab, setTab] = useState("write");
  const [error, setError] = useState<string | null>(null);
  const create = useCreateEntry();
  const update = useUpdateEntry();
  const speech = useSpeechToText((text) =>
    setContent((c) => (c && !/\s$/.test(c) ? `${c} ${text}` : `${c}${text}`)),
  );

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!content.trim() && !title.trim()) return setError("Write something first.");
    speech.stop();
    const body = {
      title: title.trim() || null,
      content,
      entry_date: day,
      mood,
      tags: tags.split(/[,\s]+/).map((t) => t.replace(/^#/, "")).filter(Boolean),
    };
    try {
      const saved = entry ? await update.mutateAsync({ id: entry.id, body }) : await create.mutateAsync(body);
      toast.success(entry ? "Entry updated" : "Entry saved");
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <form onSubmit={save} className="grid gap-4">
      <FormError message={error} />
      <div className="flex flex-wrap items-center gap-2">
        <DatePicker
          value={day}
          onChange={(v) => v && setDay(v > today ? today : v)}
          today={today}
          allowClear={false}
          weekStartsOn={user.preferences.week_starts_on}
          className="w-44"
        />
        <MoodPicker value={mood} onChange={setMood} />
      </div>
      <Input
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        maxLength={200}
        placeholder="Title (optional)"
        aria-label="Title"
        className="font-display h-12 border-none px-0 text-3xl shadow-none focus-visible:ring-0 md:text-3xl"
      />
      <Tabs value={tab} onValueChange={setTab}>
        <div className="flex items-center justify-between">
          <TabsList>
            <TabsTrigger value="write">Write</TabsTrigger>
            <TabsTrigger value="preview">Preview</TabsTrigger>
          </TabsList>
          {speech.supported && (
            <Button
              type="button"
              size="sm"
              variant={speech.listening ? "secondary" : "ghost"}
              onClick={speech.listening ? speech.stop : speech.start}
              aria-pressed={speech.listening}
            >
              {speech.listening ? <MicOff /> : <Mic />}
              {speech.listening ? "Stop dictation" : "Dictate"}
            </Button>
          )}
        </div>
      </Tabs>
      {tab === "write" ? (
        <div className="grid gap-1">
          <Textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            rows={14}
            maxLength={100_000}
            aria-label="Entry"
            placeholder="How was your day? Markdown works: **bold**, - lists, > quotes"
            className="min-h-72 resize-y text-[15px] leading-7"
          />
          {speech.listening && (
            <p className="text-muted-foreground text-xs" aria-live="polite">
              <span className="mr-1.5 inline-block size-1.5 animate-pulse rounded-full bg-destructive" />
              Listening… {speech.interim}
            </p>
          )}
          {speech.error && <p className="text-destructive text-xs">{speech.error}</p>}
        </div>
      ) : (
        <div className="markdown bg-muted/40 min-h-72 rounded-lg px-4 py-3">
          {content.trim() ? (
            <Markdown remarkPlugins={[remarkGfm]}>{content}</Markdown>
          ) : (
            <p className="text-muted-foreground">Nothing to preview yet.</p>
          )}
        </div>
      )}
      <Input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="Tags: gratitude, work" aria-label="Tags" />
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={create.isPending || update.isPending}>
          {entry ? "Save" : "Save entry"}
        </Button>
      </div>
    </form>
  );
}

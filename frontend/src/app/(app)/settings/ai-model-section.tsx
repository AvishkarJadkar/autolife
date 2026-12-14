"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Check, CircleAlert, ExternalLink, Loader2, Plug } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { PasswordInput } from "@/components/auth/password-input";
import { ErrorState } from "@/components/common/empty-state";
import { Field } from "@/components/common/field";
import { SettingsCard } from "@/components/settings/section";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { AIModelInput, AISettings, AITestResult } from "@/types";

type Settings = AISettings;
type ModelIn = AIModelInput;
type TestOut = AITestResult;
type Provider = ModelIn["provider"];

const PROVIDERS: {
  id: Provider;
  name: string;
  blurb: string;
  model: string;
  modelHint: React.ReactNode;
  url?: string;
  key: "required" | "optional" | "none";
  keyLink?: string;
  thinking: boolean; // default for "skip thinking"
}[] = [
  {
    id: "ollama",
    name: "Ollama",
    blurb: "Free. Runs a model on your own computer.",
    model: "",
    modelHint: (
      <>
        The name from <code>ollama list</code>, e.g. <code>qwen3.5:4b</code> or <code>llama3.2</code>. Pick one that
        supports tools.
      </>
    ),
    url: "http://localhost:11434/v1",
    key: "none",
    thinking: true,
  },
  {
    id: "openai",
    name: "OpenAI",
    blurb: "ChatGPT's models, with your OpenAI API key.",
    model: "",
    modelHint: "An OpenAI model id from your account, e.g. a GPT mini model for low cost.",
    key: "required",
    keyLink: "https://platform.openai.com/api-keys",
    thinking: false,
  },
  {
    id: "anthropic",
    name: "Claude",
    blurb: "Anthropic's Claude, with your Anthropic API key.",
    model: "claude-opus-5-5",
    modelHint: "A Claude model id, e.g. claude-opus-5-5.",
    key: "required",
    keyLink: "https://console.anthropic.com/settings/keys",
    thinking: false,
  },
  {
    id: "gemini",
    name: "Gemini",
    blurb: "Google's Gemini, with a Google AI Studio API key.",
    model: "",
    modelHint: "A Gemini model id from Google AI Studio.",
    key: "required",
    keyLink: "https://aistudio.google.com/apikey",
    thinking: false,
  },
  {
    id: "custom",
    name: "Other",
    blurb: "Any OpenAI-compatible API: OpenRouter, Groq, LM Studio, vLLM…",
    model: "",
    modelHint: "The model id that service expects.",
    url: "",
    key: "optional",
    thinking: false,
  },
];

const aiKey = ["me", "ai"] as const;

export function AIModelSection() {
  const q = useQuery({ queryKey: aiKey, queryFn: () => api<Settings>("/me/ai") });
  if (q.isPending) return <Skeleton className="h-96 rounded-xl" />;
  if (q.isError) return <ErrorState message={errorMessage(q.error)} onRetry={() => q.refetch()} />;
  // Re-mount the form when the saved settings change, so it starts from them.
  return <AIModelForm key={q.data.own?.updated_at ?? "none"} settings={q.data} />;
}

function AIModelForm({ settings }: { settings: Settings }) {
  const qc = useQueryClient();
  const own = settings.own;
  const [provider, setProvider] = useState<Provider>(own?.provider ?? "ollama");
  const preset = PROVIDERS.find((p) => p.id === provider)!;
  const [model, setModel] = useState(own?.model ?? preset.model);
  const [baseUrl, setBaseUrl] = useState(own?.base_url ?? preset.url ?? "");
  const [apiKey, setApiKey] = useState("");
  const [skipThinking, setSkipThinking] = useState(own?.disable_thinking ?? preset.thinking);
  const [test, setTest] = useState<TestOut | null>(null);
  const keptKey = own && own.provider === provider && own.has_api_key;

  const pick = (id: Provider) => {
    const p = PROVIDERS.find((x) => x.id === id)!;
    setProvider(id);
    const saved = own?.provider === id ? own : null;
    setModel(saved?.model ?? p.model);
    setBaseUrl(saved?.base_url ?? p.url ?? "");
    setSkipThinking(saved?.disable_thinking ?? p.thinking);
    setApiKey("");
    setTest(null);
  };

  const body = (): ModelIn => ({
    provider,
    model: model.trim(),
    base_url: preset.url !== undefined ? baseUrl.trim() || null : null,
    api_key: apiKey.trim() || null,
    clear_api_key: false,
    disable_thinking: provider === "anthropic" ? false : skipThinking,
  });

  const invalidate = () =>
    Promise.all([qc.invalidateQueries({ queryKey: aiKey }), qc.invalidateQueries({ queryKey: ["assistant"] })]);
  const save = useMutation({
    mutationFn: () => api<Settings>("/me/ai", { method: "PUT", body: body() }),
    onSuccess: async () => {
      toast.success("AI model saved. AutoLife will use it from now on.");
      await invalidate();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const runTest = useMutation({
    mutationFn: () => api<TestOut>("/me/ai/test", { method: "POST", body: body() }),
    onSuccess: setTest,
    onError: (e) => setTest({ ok: false, message: errorMessage(e), latency_ms: 0 }),
  });
  const remove = useMutation({
    mutationFn: () => api<Settings>("/me/ai", { method: "DELETE" }),
    onSuccess: async () => {
      toast.success(settings.server.available ? "Back to AutoLife's model" : "Your model was removed");
      await invalidate();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const missing =
    !model.trim() ||
    (preset.url !== undefined && !baseUrl.trim()) ||
    (preset.key === "required" && !apiKey.trim() && !keptKey);
  const busy = save.isPending || runTest.isPending;

  return (
    <div className="grid gap-6">
      <SettingsCard title="AI model" description="Choose the model behind the assistant, daily briefing and email summaries.">
        <CurrentModel settings={settings} />
      </SettingsCard>

      <SettingsCard
        title="Use your own model"
        description="Connect a model you run or pay for. Your API key is encrypted and never shown again."
        footer={
          <>
            {own && (
              <Button variant="ghost" size="sm" className="mr-auto" disabled={remove.isPending} onClick={() => remove.mutate()}>
                {settings.server.available ? "Use AutoLife's model instead" : "Remove my model"}
              </Button>
            )}
            <Button variant="outline" size="sm" disabled={missing || busy} onClick={() => runTest.mutate()}>
              {runTest.isPending ? <Loader2 className="animate-spin" /> : <Plug />} Test connection
            </Button>
            <Button size="sm" disabled={missing || busy} onClick={() => save.mutate()}>
              {save.isPending && <Loader2 className="animate-spin" />} Save
            </Button>
          </>
        }
      >
        <fieldset className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <legend className="sr-only">Provider</legend>
          {PROVIDERS.map((p) => (
            <button
              key={p.id}
              type="button"
              aria-pressed={provider === p.id}
              onClick={() => pick(p.id)}
              className={cn(
                "hover:bg-muted/50 grid gap-0.5 rounded-lg border p-3 text-left transition-colors",
                provider === p.id && "border-foreground/40 bg-muted/60 ring-foreground/10 ring-2",
              )}
            >
              <span className="text-sm font-medium">{p.name}</span>
              <span className="text-muted-foreground text-xs">{p.blurb}</span>
            </button>
          ))}
        </fieldset>

        {preset.url !== undefined && (
          <Field
            id="ai-url"
            label="Server URL"
            hint={
              provider === "ollama" ? (
                settings.private_urls_allowed ? (
                  <>Ollama&apos;s OpenAI-compatible address. On the computer running AutoLife this is usually the default.</>
                ) : (
                  <>
                    This AutoLife server is online, so it can&apos;t reach <code>localhost</code> on your computer. Share
                    Ollama through a tunnel (for example Cloudflare Tunnel or ngrok) and paste its https address,
                    ending in <code>/v1</code>.
                  </>
                )
              ) : (
                "The API's base URL, usually ending in /v1."
              )
            }
          >
            <Input id="ai-url" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://…/v1" autoComplete="off" />
          </Field>
        )}

        <Field id="ai-model" label="Model" hint={preset.modelHint}>
          <Input id="ai-model" value={model} onChange={(e) => setModel(e.target.value)} maxLength={200} autoComplete="off" />
        </Field>

        {preset.key !== "none" && (
          <Field
            id="ai-key"
            label={preset.key === "required" ? "API key" : "API key (if the service needs one)"}
            labelAction={
              preset.keyLink && (
                <a href={preset.keyLink} target="_blank" rel="noreferrer noopener" className="text-muted-foreground hover:text-foreground inline-flex items-center gap-1 text-xs">
                  Get a key <ExternalLink className="size-3" />
                </a>
              )
            }
            hint={keptKey ? `Saved key ${own?.api_key_hint ?? ""} is kept. Enter a new one to replace it.` : undefined}
          >
            <PasswordInput
              id="ai-key"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={keptKey ? "••••••••  (saved)" : ""}
              autoComplete="off"
            />
          </Field>
        )}

        {provider !== "anthropic" && (
          <label className="flex items-start justify-between gap-6">
            <span className="grid gap-0.5">
              <span className="text-sm font-medium">Skip “thinking” (faster)</span>
              <span className="text-muted-foreground text-xs">
                Reasoning models such as Qwen 3.5 can think for minutes before answering on a home computer. Turn off
                if your service rejects the <code>reasoning_effort</code> option.
              </span>
            </span>
            <Switch checked={skipThinking} onCheckedChange={setSkipThinking} />
          </label>
        )}

        {runTest.isPending && (
          <p className="text-muted-foreground flex items-center gap-2 text-sm">
            <Loader2 className="size-4 animate-spin" /> Asking the model to reply… a local model can take a minute to load.
          </p>
        )}
        {test && !runTest.isPending && (
          <p className={cn("flex items-start gap-2 text-sm", test.ok ? "text-emerald-600 dark:text-emerald-400" : "text-destructive")}>
            {test.ok ? <Check className="mt-0.5 size-4 shrink-0" /> : <CircleAlert className="mt-0.5 size-4 shrink-0" />}
            <span>
              {test.message}
              {test.latency_ms > 0 && <span className="text-muted-foreground"> ({(test.latency_ms / 1000).toFixed(1)} s)</span>}
            </span>
          </p>
        )}

        <p className="text-muted-foreground text-xs">
          When you use AI features, the text they need (your message, and relevant tasks, events, memories or the email
          being summarised) is sent to this provider under its own terms.
        </p>
      </SettingsCard>
    </div>
  );
}

function CurrentModel({ settings }: { settings: Settings }) {
  const own = settings.own;
  const text = own
    ? `Your own model: ${own.label} · ${own.model}`
    : settings.server.available
      ? `AutoLife's model: ${settings.server.model}`
      : "No AI model connected yet. Add your own below.";
  return (
    <div className="flex items-center gap-3 text-sm">
      <div className="bg-muted flex size-9 shrink-0 items-center justify-center rounded-lg">
        <Bot className="size-4" />
      </div>
      <span className={cn(!own && !settings.server.available && "text-muted-foreground")}>{text}</span>
    </div>
  );
}

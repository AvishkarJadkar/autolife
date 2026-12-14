# AI Life OS — Architecture & Build Plan

_Status: Stages 1–3 complete · 2026-12-13_

## 0. Starting point

- Repository contains only `CLAUDE.md` (the product brief). Not yet a git repo.
- Toolchain on this machine: Node 22.17, npm 11, Python 3.12.6, uv 0.5.9, git 2.49, Docker 29 (installed, **daemon not running**).
- No local PostgreSQL or Redis → both will run via `docker compose`. Docker Desktop must be started before the backend can run.

## 1. Repository layout (monorepo, no microservices)

```
autolife/
├── docker-compose.yml        # postgres (pgvector/pgvector:pg16) + redis:7
├── .env.example
├── README.md
├── docs/                     # PLAN.md, API.md, DEPLOYMENT.md, ARCHITECTURE.md
├── backend/                  # Python 3.12, managed with uv
│   ├── pyproject.toml
│   ├── alembic/              # migrations
│   ├── app/
│   │   ├── main.py           # FastAPI app factory, middleware, routers
│   │   ├── core/             # config (pydantic-settings), security, logging, errors, rate limit
│   │   ├── db/               # engine, async session, Base, mixins (timestamps, soft delete, owner)
│   │   ├── models/           # SQLAlchemy models, one file per domain
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── repositories/     # data access, always scoped by user_id
│   │   ├── services/         # business logic (tasks, reminders, calendar, journal, goals, memory…)
│   │   ├── api/v1/           # thin routers → services
│   │   ├── ai/
│   │   │   ├── providers/    # LLMProvider interface + anthropic, openai-compatible adapters
│   │   │   ├── tools/        # tool registry, one module per domain, Pydantic arg schemas
│   │   │   ├── orchestrator.py  # agent loop: stream → tool calls → policy → execute/approve
│   │   │   ├── policy.py     # risk levels + permission checks
│   │   │   └── prompts/
│   │   ├── integrations/     # base connector + google/ (oauth, gmail, calendar)
│   │   ├── workflows/        # automation engine + built-in workflows
│   │   └── worker/           # arq worker: scheduler tick, jobs
│   └── tests/
└── frontend/                 # Next.js (App Router), TS, Tailwind, shadcn/ui, Lucide, TanStack Query
    ├── src/app/(auth)/       # login, signup
    ├── src/app/(onboarding)/
    ├── src/app/(app)/        # home, assistant, tasks, calendar, reminders, email, journal, goals, memory, automations, settings
    ├── src/components/ui/    # shadcn primitives
    ├── src/components/       # shell (sidebar, command palette), feature components
    ├── src/lib/              # api client, query keys, hooks, date utils
    └── src/types/            # generated from the backend OpenAPI schema
```

## 2. Key technical decisions

| Area | Decision | Why |
|---|---|---|
| Auth | Email + password (argon2id) and, later, Google sign-in. **Server-side sessions** in an httpOnly, Secure, SameSite=Lax cookie; session rows in Postgres with a Redis cache. | No tokens in JS, easy to revoke, simple CSRF story. |
| CSRF | Double-submit token (header `X-CSRF-Token` must match cookie) on all mutating requests. | Cookie auth needs it. |
| Frontend ↔ backend | Next.js rewrites `/api/*` → FastAPI, so everything is same-origin. | Cookies just work; no CORS sprawl. |
| API types | Generate TS types from FastAPI's OpenAPI (`openapi-typescript`). | One source of truth. |
| Ownership | Every personal table has `user_id` FK + index; repositories take `user_id` as a required argument and never query without it. Postgres Row-Level Security added in Stage 6 as defence in depth. | Brief requires DB- and backend-level enforcement. |
| Time | Store UTC (`timestamptz`); user timezone in profile; recurrence as RFC 5545 RRULE strings via `python-dateutil` + `zoneinfo`. | Correct DST handling, standard format shared by tasks, reminders, events, habits. |
| Search | Postgres full-text (`tsvector` + GIN) for tasks, journal, emails cache; pgvector for memory/journal semantic search when an embedding provider is configured, FTS fallback otherwise. | Works with zero paid APIs. |
| Background jobs | **arq** (async, Redis-backed, built-in cron). A scheduler tick every ~30 s claims due rows (`next_fire_at <= now()`, `FOR UPDATE SKIP LOCKED`) and enqueues delivery jobs. The DB is the source of truth, so restarts lose nothing. | Fits async FastAPI; lighter than Celery; not browser timers. |
| Real-time | Server-Sent Events for notifications and assistant streaming. | One-way, simple, proxy-friendly. |
| Notifications | In-app (SSE + notifications table), browser Notification API (with permission), email via SMTP when configured. Web Push later. | Matches brief, no extra vendors. |
| Credentials | OAuth tokens encrypted at rest (Fernet, key from env), never returned to the frontend. | Security requirement. |
| Rate limiting | Redis sliding window per user/IP (auth endpoints and AI endpoints stricter). | Abuse + cost control. |
| Rich text | Markdown editor (TipTap with markdown serialization) for journal. | Rich editing, portable storage. |
| Voice input | Browser Web Speech API where supported; server-side transcription as an optional provider later. | No paid dependency for v1. |

## 3. AI layer

**Provider abstraction** — `LLMProvider` protocol: `stream_chat(messages, tools, system) -> AsyncIterator[Event]`, `embed(texts)`. Adapters:
- `AnthropicProvider` (Claude, native tool use)
- `OpenAICompatibleProvider` (OpenAI, OpenRouter, Groq, **Ollama for fully local/free use**)

Selected by env (`AI_PROVIDER`, `AI_MODEL`, keys). If nothing is configured, the assistant UI shows a clear "connect a model" state — never a fake reply.

**Tool registry** — each tool declares: name, description, Pydantic args model, `risk` (`read` | `reversible` | `external`), and a handler that calls the **same service layer as the REST API** with the authenticated user's context (so AI calls cannot bypass authorisation). Tools: `create/update/delete/search_tasks`, `create_reminder`, `create/update_calendar_event`, `find_free_slots`, `create_journal_entry`, `search_journal`, `search_emails`, `draft_email`, `send_email`, `retrieve/save_user_memory`, `generate_daily_plan`, `generate_weekly_summary`, goal/habit tools.

**Orchestrator loop**
1. Build context: system prompt + user profile/timezone/now + relevant memories (retrieved, not dumped) + recent conversation window.
2. Stream model output to the client over SSE.
3. On tool call → validate args → policy check:
   - `read` → execute.
   - `reversible` → execute per user preference ("auto" or "ask"), log to `activity_logs`, offer undo.
   - `external` / destructive → create an `action_approvals` row and render an **approval card** (exact recipient/subject/body, event diff, etc.). Execution resumes only after the user approves.
4. Record every call in `tool_executions` (args, status, result, error, latency). Results fed back to the model; the model reports outcomes based on real results only.
5. External content (emails, docs) is wrapped as untrusted data in prompts and can never grant permissions.

**Memory** — explicit "remember this" saves immediately; the system may *propose* extracted memories, which the user confirms. Memories have type (person, project, preference, date, commitment…), source, optional embedding, and are viewable/editable/deletable in the Memory page. Conversations have a configurable retention period.

## 4. Data model (initial)

Identity: `users`, `user_profiles` (name, timezone, locale, lifestyle), `user_preferences` (theme, notification, AI autonomy), `sessions`.
Productivity: `tasks` (priority enum, status, due_at, rrule, parent for recurrence series, category, soft delete), `subtasks`, `tags` + `task_tags`, `reminders` (rrule, next_fire_at, snoozed_until, status), `calendar_events` (start/end, rrule, source local/google, external_id, etag), `journal_entries` (markdown, mood, tsvector, embedding), `goals`, `milestones`, `habits`, `habit_logs`.
AI: `conversations`, `messages`, `tool_executions`, `memories`.
Integrations: `connected_accounts`, `oauth_credentials` (encrypted), `email_threads_cache` (metadata only + summaries).
Automation: `automation_workflows`, `automation_runs`, `automation_run_steps`, `action_approvals`.
System: `notifications`, `activity_logs` (audit trail).

All tables: UUID PKs, `created_at`/`updated_at`, `deleted_at` where soft delete makes sense, FKs with `ON DELETE CASCADE` from `users` (for account deletion), indexes on `(user_id, …)` access paths.

## 5. Design system

- Neutral palette (zinc/stone) with one restrained accent; CSS-variable tokens for light/dark via `next-themes`.
- Inter (UI) + a mono for metadata; tight type scale, no oversized headings.
- shadcn/ui primitives, Lucide icons, subtle 1px borders, soft shadows, 150–200 ms transitions, respects `prefers-reduced-motion`.
- Shell: collapsible sidebar (11 sections from the brief), top bar with search + notifications, **⌘/Ctrl+K command palette** (navigate, create task/event/reminder/journal, ask assistant).
- Every list ships with loading skeleton, empty state, error state with retry.

## 6. Build stages and exit criteria

Each stage ends with: app runs, tests pass, manual browser check, docs updated. No moving on with critical errors.

### Stage 1 — Foundation
- git init, monorepo scaffolding, docker-compose (pgvector + redis), `.env.example`.
- Backend: config, logging, error handling, DB session, Alembic baseline, users/profiles/preferences/sessions, signup/login/logout/me, CSRF, rate limiting.
- Frontend: Next.js + Tailwind + shadcn, theme, auth pages, onboarding (profile → timezone → preferences → optional Google → intro), app shell with sidebar + command palette, Home dashboard skeleton wired to real (empty) data.
- **Exit:** a user can sign up, onboard, log in/out, see the shell in light/dark; auth tests pass.

### Stage 2 — Core productivity
- Tasks (CRUD, priorities, due dates, tags, subtasks, recurrence, 5 views, search/filter).
- Reminders (one-time + recurring, snooze, complete) + arq worker + scheduler tick + in-app/browser notifications via SSE.
- Calendar (day/week/month views, CRUD, recurrence expansion, conflict detection, free-slot finder, tasks with due dates on calendar).
- Journal (markdown editor, tags, mood, FTS search, voice input).
- Goals & habits (milestones, linked tasks, habit logs, streaks, progress charts).
- Home dashboard populated from real data.
- **Exit:** all modules CRUD end-to-end; a reminder created for 2 minutes out fires through the worker even after a backend restart; service-layer tests for recurrence, streaks, conflicts, ownership isolation.

### Stage 3 — AI intelligence
- Provider abstraction + Anthropic and OpenAI-compatible adapters.
- Tool registry, policy, orchestrator, `tool_executions`, approval cards.
- Assistant UI: streaming, tool-status chips, approvals, suggested prompts, conversation history + search.
- Daily plan (calendar + tasks + deadlines → proposed time blocks, applied only on approval, never overwriting events), weekly summary, memory save/retrieve/extract, journal summaries.
- Home "daily briefing" from the same planner.
- **Exit:** "Remind me to pay electricity bill on the 15th" creates a real reminder; "plan my day" produces a plan from real data; tests use a scripted fake provider to verify the loop, policy and failure reporting.
- **Done.** Built as planned, except journal summaries and automatic memory extraction from every conversation. The assistant can search the journal and write reflections on request, and it suggests memories (which you confirm) instead of saving them silently. Verified live against Ollama (`qwen3.5:4b`). The Claude adapter is unit-tested but not yet run against the live API.

### Stage 4 — Google integrations — **Done (verified against real Google)**
- Google OAuth (connect/disconnect, scopes per feature, encrypted tokens, refresh).
- Gmail: inbox list, search, thread view + AI summary, "needs reply" detection, draft, send-after-approval, email → task, follow-up reminders.
- Google Calendar: two-way sync (incremental sync tokens), conflicts surfaced, external edits only via approval.
- **Exit:** works against real Google APIs **once credentials are provided**; until then, UI shows "requires setup" and docs describe the Google Cloud console steps. No simulated success.

### Stage 5 — Automation engine — **Done**
- Done: engine (`backend/app/automation/`) with per-step status, retries, approval gates that pause and resume, cancel, weekly schedules in the user's timezone, crash recovery; Weekly Review, Daily Planning and Email Follow-up; Automations page with live run detail and history.
- Done: Goal Planning (questions gate, milestones + tasks, recurring focus sessions).
- Done: Permissions (Settings → Permissions): per-action Automatic / Ask me / Off within what each risk level allows, revocation that withdraws waiting approvals and blocks automations, connected apps; full activity log with filters (Settings → Activity).
- Later: event triggers (e.g. "when an email arrives").

Original scope:
- Workflow definitions (trigger: manual / schedule / event; steps: tool calls + LLM steps + approval gates), runs with per-step status, retries, history.
- Built-ins: Daily Planning, Email Follow-up, Goal Planning, Weekly Review.
- Permissions page: per-tool autonomy and revocation; activity log viewer.
- **Exit:** scheduled weekly review runs in the worker and lands as a notification + report; approval-gated steps pause and resume correctly.

### Stage 6 — Polish & hardening — **Done**
- Done: data export (Settings → Account), phone layouts checked page by page at 375 px.
- Done: Playwright suite (27 tests) including axe accessibility scans of every page, and the fixes they found (control names, contrast, keyboard access to the calendar).
- Done: Docker images, Compose stack with Caddy HTTPS, deployment guide (`docs/DEPLOYMENT.md`); verified end to end on localhost.
- Done: email notifications over SMTP with address confirmation; verified against a local SMTP server (no commercial provider tried yet).
- Done: Postgres row-level security (role `autolife_app`, owner-only policies on every personal table, signed-in work runs under it).
- Later: Vitest component tests; performance profiling under realistic data volumes; a deployment on a real domain.

Original scope:
- Accessibility pass (keyboard, focus, ARIA, contrast), responsive/mobile layouts, performance (query caching, pagination, indexes), Postgres RLS, security review, data export (JSON zip) and account deletion, Playwright smoke tests, deployment docs (Docker images; e.g. Vercel + Fly/Render + managed Postgres/Redis).

## 7. Testing strategy

- Backend: pytest + pytest-asyncio + httpx `AsyncClient`, against a real Postgres test DB from docker-compose (transaction rollback per test). Focus: auth, ownership isolation, recurrence/timezones, reminder scheduling, policy/approvals, orchestrator with a fake provider.
- Frontend: Vitest + Testing Library for logic-heavy components; Playwright smoke flows (signup → task → reminder → assistant).

## 8. Things I need from you (not blocking Stages 1–2)

1. **Start Docker Desktop** — Postgres and Redis run in containers.
2. **LLM provider**: Anthropic and OpenAI-compatible (incl. Ollama) adapters are built. Development used local Ollama; to verify Claude live, set `AI_PROVIDER=anthropic` with a key or `ant auth login`.
3. **Google Cloud OAuth client** (Stage 4): client ID/secret with Gmail + Calendar APIs enabled. I'll document the setup steps.

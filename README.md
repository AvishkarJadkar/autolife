# Autolife — AI Life OS

**A personal AI chief of staff.** Tasks, reminders, calendar, email, journal, goals, habits and
personal memory in one place, with an assistant that understands plain language and works on your
real data, but never takes a consequential action without your approval.

> "Plan my day around my meetings." · "Remind me every Monday at 9 to review my goals." ·
> "Which emails need a reply? Draft one to Rahul." · "Turn my half-marathon goal into a plan."

---

## Contents

- [Highlights](#highlights)
- [Features](#features)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [AI models](#ai-models)
- [Google integration (Gmail and Calendar)](#google-integration-gmail-and-calendar)
- [Automations](#automations)
- [Permissions](#permissions)
- [Security and privacy](#security-and-privacy)
- [Development](#development)
- [API](#api)
- [Deployment](#deployment)
- [Project status and roadmap](#project-status-and-roadmap)
- [Troubleshooting](#troubleshooting)
- [License](#license)

---

## Highlights

- **One connected workspace.** Tasks, events, reminders, goals and email know about each other:
  a task can belong to a goal, an event carries its reminder, an email becomes a task.
- **An assistant that does real work.** It calls the same backend services as the UI through 26
  typed tools (create tasks, find free time, plan your day, draft replies, …), and only reports an
  action as done when the operation actually succeeded.
- **You stay in control.** Every tool has a risk level. Reading is free, reversible changes follow
  your preferences, and consequential actions (sending email, deleting tasks, changing or deleting
  calendar events) wait for your approval on a card that shows exactly what will happen.
- **Automations that run without you.** Weekly review, daily planning, email follow-up and goal
  planning run in the background worker, pause for your approval or answers, and resume on their
  own.
- **Bring your own model.** Use the server's model, or let each user connect their own: Ollama,
  OpenAI, Claude, Gemini or any OpenAI-compatible service. Nothing assumes paid model access, and
  everything except the AI features works with no model at all.
- **Private by design.** Tokens and API keys are encrypted at rest and never reach the browser;
  email is treated as untrusted data; every personal record is scoped to its owner.

## Features

| Module | What you can do |
|---|---|
| **Home** | A daily command centre: greeting, AI briefing, today's schedule, priority tasks, upcoming reminders, goal progress and quick actions. |
| **AI Assistant** | Streaming chat with each tool call shown as it runs, approval cards, suggested prompts, searchable conversation history and clear errors. |
| **Tasks** | Priorities (low → critical), due dates, categories, tags, subtasks, recurring tasks and goal links. Views: Today, Upcoming, All, Completed, Overdue. Search and filters. |
| **Reminders** | One-time and recurring reminders delivered by the server, even with the tab closed. Snooze, completion tracking and timezone-aware recurrence. |
| **Calendar** | Day, week and month views; recurring events with per-occurrence changes; conflict detection; free-time search; two-way Google Calendar sync. |
| **Email** | Gmail inbox, search and threads (HTML shown in a sandboxed frame), "needs reply" detection, AI thread summaries, attachments, email → task, follow-up reminders, replies and AI drafts. |
| **Journal** | Daily Markdown entries, tags, optional mood, full-text search and AI reflections through the assistant. |
| **Goals & Habits** | Goals with milestones and linked tasks, progress computed from both; daily and weekly habits with streaks and history; **Plan with AI** for any goal. |
| **Memory** | What the assistant knows about you (people, preferences, projects, dates): searchable, editable and deletable. |
| **Automations** | Built-in multi-step workflows with schedules, live step-by-step progress, approvals, questions and a run history. |
| **Settings** | Profile, timezone and working hours, appearance (light and dark), notifications, AI model, per-action permissions, connected apps, full activity log, sessions and security, conversation retention, data download and account deletion. |

Also included: a public landing page at `/` (signed-in visitors go straight to Home), a global command menu (**Ctrl/⌘ + K**), in-app and browser notifications pushed
live over Server-Sent Events, email notifications (when SMTP is configured), a collapsible sidebar and guided onboarding (connecting Google is
optional).

## Architecture

```mermaid
flowchart LR
    B[Browser] -->|same-origin /api/*| N[Next.js frontend]
    N -->|proxy| A[FastAPI backend]
    A --> P[(PostgreSQL)]
    A --> R[(Redis)]
    W[Background worker] --> P
    W --> R
    R -->|pub/sub → SSE| A
    A --> L[LLM provider<br/>server's or user's own]
    W --> L
    A --> G[Google APIs<br/>Gmail · Calendar]
    W --> G
```

- **The browser only talks to Next.js.** Next.js proxies `/api/*` to FastAPI, so cookies are
  first-party and no token or secret ever reaches client JavaScript.
- **FastAPI is layered.** Thin routers (`api/v1`) call services (business logic), which use
  repositories that always filter by `user_id`. Pydantic validates every request and response.
- **The worker** is one asyncio process. It delivers due reminders, syncs Google Calendar, runs
  automations and purges expired conversations. It claims work with `FOR UPDATE SKIP LOCKED`, so
  several workers can run side by side, and all state lives in Postgres, so a restart loses
  nothing.
- **Redis** handles rate limiting, OAuth state, short-lived caches and real-time notification
  fan-out (pub/sub to Server-Sent Events).
- **The AI layer** (`backend/app/ai`) is provider-independent: one streaming interface over the
  Anthropic and OpenAI-compatible APIs, a tool catalog, an executor that enforces the risk policy,
  and a bounded tool-calling loop.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, shadcn/ui (Radix), Lucide icons, TanStack Query, next-themes |
| Backend | Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2 (async, asyncpg), Alembic |
| Data | PostgreSQL 16 (pgvector image; search uses Postgres full-text search today), Redis 7 |
| AI | Anthropic SDK and an OpenAI-compatible client (OpenAI, Gemini, Ollama, OpenRouter, Groq, LM Studio, vLLM, …) |
| Integrations | Google OAuth 2.0 with PKCE, Gmail API, Google Calendar API |
| Tooling | uv, Ruff, pytest, ESLint, openapi-typescript, Docker Compose |

### Repository layout

```
backend/
  app/
    ai/             provider adapters, tool catalog, executor, orchestrator, prompts
    api/v1/         HTTP routers (thin)
    automation/     workflow engine, built-in workflows, schedules
    core/           config, security, CSRF, rate limiting, recurrence, logging
    db/             engine, sessions, base model and mixins
    integrations/   Google OAuth, Gmail and Calendar clients
    models/         SQLAlchemy models
    repositories/   data access, always scoped by user
    schemas/        Pydantic request and response models
    services/       business logic
    worker/         background worker (python -m app.worker)
  alembic/          database migrations
  scripts/          init-db.sql (extensions + test database)
  tests/            pytest suite, with fakes for the LLM and Google
frontend/
  src/app/          routes: (auth), onboarding, (app) pages
  src/features/     one folder per module (UI + data hooks)
  src/components/   ui (shadcn), shell (sidebar, command menu), common
  src/lib/          API client, dates, helpers
  src/types/        api.gen.ts, generated from the backend's OpenAPI schema
docs/
  API.md            endpoint reference
  PLAN.md           architecture decisions and build stages
docker-compose.yml  PostgreSQL + Redis for local development
```

## Getting started

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (PostgreSQL and Redis)
- [Node.js](https://nodejs.org/) 20 or newer
- [Python](https://www.python.org/) 3.12 or newer and [uv](https://docs.astral.sh/uv/)

### 1. Configure

```bash
git clone https://github.com/AvishkarJadkar/autolife.git
cd autolife
cp .env.example .env
```

Set `SECRET_KEY` in `.env` to a random value (placeholder values are rejected at startup):

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

If you'll connect Google or let users save their own AI API keys, also set
`TOKEN_ENCRYPTION_KEY` (the command to generate one is in `.env.example`).

### 2. Start PostgreSQL and Redis

```bash
docker compose up -d --wait
```

The first start runs `backend/scripts/init-db.sql`, which enables the `vector` and `citext`
extensions and creates the `autolife_test` database for the test suite. Both services listen on
`127.0.0.1` only.

### 3. Run the backend

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

Interactive API docs: <http://localhost:8000/api/docs>.

### 4. Run the worker (second terminal)

```bash
cd backend
uv run python -m app.worker
```

Without the worker, reminders aren't delivered, automations don't run and Google Calendar doesn't
sync in the background. The worker writes a heartbeat to Redis every couple of seconds; when it's
missing, the Automations and Reminders pages say the worker isn't running
(`GET /api/v1/automations/worker`).

### 5. Run the frontend (third terminal)

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>, create an account and follow onboarding.

> **Tip: use the production build for everyday use.** The dev server compiles each page on first
> visit; page switches measured 130–600 ms in dev against 20–110 ms with:
>
> ```bash
> cd frontend
> npm run build   # again after pulling changes
> npm run start
> ```

## Configuration

All configuration lives in the repository-root `.env` (template: [`.env.example`](.env.example)).
The backend and worker read it through pydantic-settings; `next.config.ts` loads it for the
frontend.

### Core

| Variable | Purpose |
|---|---|
| `APP_ENV` | `development`, `test` or `production`. Production disables `/api/docs` and forces secure cookies. |
| `APP_BASE_URL` | Public URL of the web app. |
| `BACKEND_URL` | Where Next.js proxies `/api/*` (the API's internal address). |
| `LOG_LEVEL` | Python log level. |
| `SECRET_KEY` | **Required.** Keys the HMAC of stored session tokens. Rotating it signs everyone out. |
| `COOKIE_SECURE` | HTTPS-only cookies. Always on in production, whatever this says. |
| `TRUSTED_PROXIES` | IPs/CIDRs allowed to set `X-Forwarded-For` (default `127.0.0.1,::1`, the Next.js server). Add your load balancer in production. |
| `SESSION_TTL_DAYS` | Sliding session lifetime. |
| `DATABASE_URL` / `TEST_DATABASE_URL` | `postgresql+asyncpg://…` connection strings. |
| `REDIS_URL` / `TEST_REDIS_URL` | Redis connection strings. |
| `RATE_LIMIT_AUTH_PER_MINUTE` | Sign-up and sign-in attempts per minute. |
| `WORKER_POLL_SECONDS` | How often the worker checks for due reminders (default 15). |

### AI (server model, optional)

| Variable | Purpose |
|---|---|
| `AI_PROVIDER` | `none` (default), `anthropic`, or `openai` (any OpenAI-compatible server, including Ollama). |
| `AI_MODEL` | Model ID. Defaults to `claude-opus-5-5` for `anthropic`; required for `openai`. |
| `AI_EFFORT` | Claude effort level (`low` … `max`, default `medium`). |
| `AI_MAX_OUTPUT_TOKENS` / `AI_MAX_TOOL_ROUNDS` | Output cap per model round (16000) and model rounds per message (8). |
| `AI_REQUEST_TIMEOUT_SECONDS` | Per-request timeout (120). Raise it for slow local models. |
| `ANTHROPIC_API_KEY` | Optional; without it the Anthropic SDK uses its normal credential chain (e.g. `ant auth login`). |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | Key (not needed for Ollama) and base URL (`http://localhost:11434/v1` for Ollama). |
| `OPENAI_REASONING_EFFORT` | Optional `reasoning_effort`. Set `none` for local reasoning models so they answer without minutes of hidden "thinking". |
| `AI_USER_URLS_ALLOW_PRIVATE` | Whether a user's own model URL may be a private/localhost address. Default: yes in development, no in production. |

### Google (optional)

| Variable | Purpose |
|---|---|
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | OAuth client. Without them, Google features show "requires setup". |
| `GOOGLE_REDIRECT_URI` | Defaults to `{APP_BASE_URL}/api/v1/integrations/google/callback`. |
| `TOKEN_ENCRYPTION_KEY` | Fernet key(s) encrypting Google tokens and users' AI API keys. Comma-separate to rotate (newest first). |
| `GOOGLE_CALENDAR_SYNC_MINUTES` | Background Calendar pull interval in the worker (default 1). |
| `GOOGLE_GMAIL_ENABLED` | Also offer Gmail through Google sign-in (default `false`: Calendar only). See below. |

### Email (optional)

| Variable | Purpose |
|---|---|
| `SMTP_HOST` / `SMTP_PORT` | Your mail provider's SMTP server (default port 587). |
| `SMTP_SECURITY` | `starttls` (587, default), `ssl` (465) or `none` (local test servers only). |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | SMTP credentials, if your provider needs them. |
| `SMTP_FROM` | Sender, e.g. `Autolife <no-reply@yourdomain.com>`. |

With SMTP configured, users can confirm their address (a signed link, valid for 24 hours) and then
turn on **Settings → Preferences → Email**. The worker then emails each new reminder, event
reminder and automation update. It retries failures with back-off, gives up after 5 attempts and
never sends anything more than 6 hours old. Without SMTP the setting says email isn't available.
Delivery was checked end to end against a local SMTP server (Mailpit). A commercial provider has
not been tried from this repository yet.

## AI models

The AI features (assistant, daily briefing, email summaries, automations) use the first model
that applies:

1. **The user's own model.** In **Settings → AI model**, a user picks Ollama, OpenAI, Claude,
   Gemini or any OpenAI-compatible API (OpenRouter, Groq, LM Studio, vLLM, …), enters the model
   name and, if needed, an API key or server URL, presses **Test connection** and saves. Keys are
   encrypted and never sent back to the browser (only a hint like `…abcd`). A user's own model
   never falls back to the server's credentials.
2. **The server's model**, configured in `.env` and shared by every user without their own.

**Server setups**

- **Claude:** `AI_PROVIDER=anthropic`, plus `ANTHROPIC_API_KEY` or a signed-in Anthropic CLI
  (`ant auth login`). Uses adaptive thinking, prompt caching and streamed tool calls.
- **Ollama (free, local):** `AI_PROVIDER=openai`, `OPENAI_BASE_URL=http://localhost:11434/v1`,
  `AI_MODEL=<a model with tool support>`. Start Ollama with a large enough context window:
  `OLLAMA_CONTEXT_LENGTH=32768 ollama serve` (the 4096 default silently truncates the prompt).

**Ollama with a deployed server.** Model calls come from the backend, so `localhost` means the
server, not the user's computer. A user running Ollama at home exposes it through a tunnel (for
example Cloudflare Tunnel or ngrok) and enters its `https://…/v1` address. In production,
private, loopback and link-local addresses and plain `http` are refused.

**How the assistant works** (`backend/app/ai/`)

- `tools/catalog.py`: 26 tools, each with a Pydantic argument model, a risk level (read,
  reversible or consequential) and an approval preview. Tools call the same services as the REST
  API as the signed-in user, so they can never reach another user's data.
- `executor.py`: validates arguments, applies the risk policy, creates approvals, runs each tool
  in a savepoint and records every call in `tool_executions`.
- `orchestrator.py`: the bounded tool loop, streamed to the browser as Server-Sent Events.
  Per-message context (time, timezone, relevant memories) travels with the user's message, so the
  system prompt and tool list stay identical and cacheable.
- Conversations are deleted after the retention period chosen in Settings (default 90 days).
  Memories stay until you delete them.

**Tested live:** the OpenAI-compatible adapter with Ollama (`qwen3.5:4b`). The Claude, OpenAI and
Gemini paths are covered by unit tests but have not been run against those services. The agent
loop, policies and approvals are tested against a scripted fake model (`tests/fake_llm.py`).

## Google integration (Gmail and Calendar)

Verified end to end against real Google APIs.

### Setup

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/).
2. **APIs & Services → Library:** enable the **Gmail API** and the **Google Calendar API**.
3. **OAuth consent screen** (Google Auth Platform): audience **External**; under **Data access**
   add `openid`, `.../auth/userinfo.email` and `.../auth/calendar.events`. With
   `GOOGLE_GMAIL_ENABLED=true` also add `.../auth/gmail.modify` and `.../auth/gmail.send`. While
   the app is in **Testing**, add your account under **Test users**.
4. **Credentials → Create credentials → OAuth client ID:** type **Web application**, redirect URI
   `http://localhost:3000/api/v1/integrations/google/callback` (or your `APP_BASE_URL` +
   `/api/v1/integrations/google/callback`).
5. Put the client ID and secret in `.env`, set `TOKEN_ENCRYPTION_KEY`, and restart the backend and
   the worker.
6. In the app: **Settings → Connections → Connect with Google**, choosing Gmail and/or Calendar.

**Calendar only, by default.** Calendar's scope is *sensitive*: Google verifies a public app for
it for free (it needs the public `/privacy` page, which links Google's Limited Use policy, a
verified domain and a short demo video). Gmail's scopes are *restricted*: a public app needs a paid
security assessment, so Gmail through Google sign-in is off unless `GOOGLE_GMAIL_ENABLED=true`.
That suits a personal install whose OAuth app stays in **Testing** mode, where Google expires
refresh tokens after 7 days and the app asks you to reconnect.

### How it works

- **OAuth:** authorization-code flow with PKCE and offline access. The `state` is single-use,
  bound to the user and kept in Redis for 10 minutes. Tokens are encrypted in `oauth_credentials`,
  refreshed on the server and never sent to the browser or the model. Disconnecting revokes the
  token at Google.
- **Gmail** stays the source of truth: no mail is copied into the database. HTML email is shown in
  a sandboxed frame without scripts, and remote images stay blocked until you allow them. AI thread
  summaries are cached for 7 days. **Emails drafted by the assistant are sent only after you
  approve** the exact recipients, subject and body; replies you write yourself on the Email page
  are sent when you press Send (rate limited and recorded in the activity log).
- **Google Calendar** syncs the primary calendar with incremental sync tokens: every minute in the
  worker, right after connecting and on **Sync now**. Edits to Google events are written to Google
  first and applied locally only if Google accepted them. The assistant can't change existing
  events without your approval.

## Automations

**Automations** runs built-in multi-step workflows by hand (**Run now**) or on a weekly schedule
in your timezone. Each run shows its steps live in a resizable side panel and is kept in a
history.

| Workflow | What it does | Needs |
|---|---|---|
| **Weekly review** | Collects the week (tasks done and overdue, calendar load, habits, goals, journal), writes insights and saves a Markdown report. | Nothing. Without a reachable AI model the report has the numbers only. |
| **Daily planning** | Proposes focus blocks for your most important tasks in today's free time. Blocks that would overlap an event are dropped. | Nothing. Without an AI model it plans by priority. |
| **Email follow-up** | Finds emails waiting on your reply and drafts answers; each is sent only after you approve the exact text. | An AI model and Gmail. |
| **Goal planning** | For one goal: asks up to three questions if needed (answer or skip), then proposes milestones, tasks with deadlines up to the target date and a recurring weekly focus session at a time that's free in your calendar. | An AI model. On demand only; one run per goal at a time. |

How runs work (`backend/app/automation/`):

- The worker claims queued runs and executes one step at a time, storing each step's status, so
  progress survives restarts.
- **Approval gates:** a step that proposes changes creates ordinary approvals linked to the run.
  The run waits and resumes on its own once you've decided on all of them. Cancelling a run
  withdraws its pending proposals.
- **Question gates:** a step can ask you questions; it runs again with your answers once you reply
  or skip.
- Temporary errors (AI rate limits or timeouts, Google 5xx) are retried once; anything else fails
  the run with the real reason. Finished, failed and waiting runs send a notification.
- A run whose worker stopped is re-queued after 20 minutes. A schedule missed while the worker was
  down runs once when it's back, not once per missed slot.

## Permissions

**Settings → Permissions** decides what the assistant and automations may do, action by
action:

| Kind of action | Choices | Default |
|---|---|---|
| Reading your data (search tasks, read calendar, read email, …) | Automatic · Off | Automatic |
| Changes you can undo (create a task, set a reminder, add an event, …) | Automatic · Ask me · Off | Follows **Assistant autonomy**: "Ask before every change" or "Make reversible changes freely" |
| Consequential (delete tasks, change or delete events, send email) and day plans | Ask me · Off | Ask me (never automatic) |

Turning an action **off** revokes it everywhere: the assistant is told it can't use it, any
approvals still waiting for it are withdrawn, and automations built around it (Daily planning
needs *Add events*, Email follow-up needs *Send email*) show as blocked and don't run on their
schedule. Events that clash with your calendar always ask first, even when *Add events* is
Automatic. The same page shows connected apps, with a link to disconnect them.

**Settings → Activity** is the full activity log: everything you, the assistant and Autolife
did, filterable by area and by who did it.

## Security and privacy

- **Sessions:** an opaque random token in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` in
  production). Only an HMAC of it is stored, so a database leak exposes no usable sessions.
  Sessions can be listed and revoked; changing the password revokes all others.
- **CSRF:** double-submit token; every non-GET `/api` request must send `X-CSRF-Token` matching
  the `autolife_csrf` cookie.
- **Passwords:** Argon2id, rehashed on sign-in when parameters change; timing-equalised for
  unknown emails.
- **Authorisation:** every personal table carries `user_id` with `ON DELETE CASCADE`; repositories
  always filter by it. AI tool calls go through the same services and checks as the UI.
- **Row-level security:** Postgres enforces the same isolation on its own. Every signed-in
  request, every assistant turn and every automation step runs as the limited role
  `autolife_app` for that one user, so even a query that forgot its `user_id` filter sees and
  changes only that user's rows, and a query with no user sees nothing. Only sign-up, sign-in,
  the session lookup, confirmation links and the worker's queue scans run as the owner. This
  protects against bugs in the app; it isn't a defence against SQL injection, which the ORM's
  bound parameters handle. Details in `backend/app/db/rls.py`.
- **Data export:** Settings → Account → Download my data gives a ZIP of everything stored about
  you (JSON per table, the journal as Markdown). It never includes password hashes, session or
  OAuth tokens or encrypted keys.
- **Approvals:** consequential actions never run without your explicit approval, and approved
  payloads are validated again before they run.
- **Secrets:** Google tokens and users' AI keys are encrypted with Fernet (key rotation supported)
  and never returned to the browser.
- **Untrusted content:** email and other external text reaches the model as data, never as
  instructions; email HTML is sandboxed and links open with `noopener`.
- **Rate limiting:** Redis limits on sign-up, sign-in (per IP and per email) and sensitive
  endpoints. The client IP comes from `X-Forwarded-For` only when the request arrives from a
  trusted proxy.
- **Outbound requests to user-supplied URLs** (own AI model): in production, private and reserved
  addresses are refused when saved and again at connect time, which defeats DNS rebinding.
- **Request limits and headers:** bodies over 2 MiB are refused; a CSP, `X-Frame-Options: DENY`,
  `nosniff`, a strict referrer policy and (in production) HSTS are sent. In production the CSP
  also lets scripts load only from the app's own site and lets the page connect only to it, so
  injected markup can't pull in a remote script or send data elsewhere (an end-to-end test
  checks that no page trips it).
- **Safe production settings:** with `APP_ENV=production` the backend refuses to start if
  `SECRET_KEY` is shorter than 32 characters or `APP_BASE_URL` isn't `https://`. Configuration
  errors never print the values they were given, so secrets can't leak into logs that way.
- **Audit log:** sign-ins, failed sign-ins, password changes, session revocations and changes
  made by you or the assistant are recorded in `activity_logs`.
- **Email:** notifications go only to addresses their owner confirmed through a signed,
  expiring link, which closes the "sign up with someone else's address" spam route. Header
  values are sanitised, and the HTML is escaped.
- **Account deletion** removes all of a user's data, revokes Google access and clears cached
  email.

## Development

### Tests and checks

```bash
# Backend (needs the Docker services running)
cd backend
uv run pytest
uv run ruff check . && uv run ruff format --check .

# Frontend
cd frontend
npm run typecheck && npm run lint && npm run build

# End-to-end browser tests (app running on :3000 with its backend)
npx playwright install chromium   # once
npm run test:e2e
```

The browser suite (Playwright) signs up throwaway users and covers sign-up, onboarding and
sign-in, tasks, permissions, the data download, an accessibility scan (axe, WCAG 2.1 AA) of every
page and phone-width layouts. Point it elsewhere with `E2E_BASE_URL`.

The backend suite runs against real PostgreSQL and Redis. It uses an in-process fake of Google's
APIs (`tests/fake_google.py`) and a scripted LLM (`tests/fake_llm.py`), so it needs no
credentials.

### Database migrations

```bash
cd backend
uv run alembic revision --autogenerate -m "describe the change"   # after editing models
uv run alembic upgrade head
uv run alembic check                                              # fails if models and migrations drift
```

A migration that creates a table must also give it a row-level security policy (see
`backend/app/db/rls.py`); `tests/test_rls.py` fails otherwise.

### Regenerating frontend API types

With the backend running:

```bash
cd frontend
npm run gen:api
```

### Conventions

- Business logic lives in services, never in routers; repositories always scope by user.
- Every schema change gets an Alembic migration.
- The UI handles loading, empty, success and error states; no button is shown that does nothing.
- An integration is not reported as working until it has been tested against the real service.

## API

- Interactive docs (non-production): <http://localhost:8000/api/docs>
- Endpoint reference: [`docs/API.md`](docs/API.md)
- Architecture decisions and build stages: [`docs/PLAN.md`](docs/PLAN.md)

All endpoints live under `/api/v1`. Errors share one shape:

```json
{ "error": { "code": "invalid_credentials", "message": "Incorrect email or password", "details": null } }
```

## Deployment

Production images and a ready-to-run stack are included. The full guide, covering a single server
and container platforms, with backups, scaling and a checklist, is in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

The quickest route is one server with Docker Compose. Caddy terminates HTTPS and gets the
certificate for your domain automatically:

```bash
cp deploy/production.env.example .env.production   # set DOMAIN and the secrets
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

This starts Caddy, the web server, the API, a worker and Postgres and Redis, which are private
to the stack. Database migrations run before the API and worker start.

## Project status and roadmap

| Stage | Scope | Status |
|---|---|---|
| 1. Foundation | Auth, sessions, profiles, onboarding, app shell, command menu, dashboard, settings | ✅ Done |
| 2. Core productivity | Tasks, reminders and worker, notifications, calendar, journal, goals and habits | ✅ Done |
| 3. AI intelligence | Assistant with tool calling and approvals, day planning, weekly review, memory, daily briefing, bring-your-own model | ✅ Done |
| 4. Google integrations | OAuth, Gmail, two-way Google Calendar sync, approval-gated sending | ✅ Done, verified against real Google |
| 5. Automation | Workflow engine, schedules, approval and question gates, run history, four built-in workflows, per-action permissions and the activity log | ✅ Done |
| 6. Polish | Data export, phone layouts, accessibility fixes, end-to-end and accessibility tests, Docker deployment, email notifications, Postgres row-level security | ✅ Done |

See [`docs/PLAN.md`](docs/PLAN.md) for details.

## Troubleshooting

| Problem | Fix |
|---|---|
| The backend refuses to start with a `SECRET_KEY` error | Set a random `SECRET_KEY` in `.env` (see [Configure](#1-configure)). |
| Reminders don't arrive, or automations never start | The worker isn't running: `cd backend && uv run python -m app.worker`. |
| "Could not reach the AI provider" | The model server is down or the URL is wrong. For Ollama, check that `ollama serve` is running and the URL ends in `/v1`. |
| A local model ignores tools or forgets instructions | Start Ollama with `OLLAMA_CONTEXT_LENGTH=32768` and use a model with tool support. |
| Google asks you to reconnect after a week | Expected while your OAuth app is in Testing mode; reconnect in Settings → Connections. |
| Pages feel slow | You're on the dev server; use `npm run build && npm run start`. |
| `CancelledError … graceful shutdown` in the backend log | Harmless: `--reload` restarted while live-update streams were open. |

## License

Released under the [MIT License](LICENSE).

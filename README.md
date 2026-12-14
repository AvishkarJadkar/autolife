# Autolife — AI Life OS

A personal AI chief of staff: tasks, reminders, calendar, email, journal, goals and memory in one
place, driven by natural language. See [`docs/PLAN.md`](docs/PLAN.md) for the architecture and
roadmap.

## Status

| Stage | Scope | State |
|---|---|---|
| 1. Foundation | Auth, sessions, profiles, onboarding, app shell, command menu, dashboard, settings | **Done** |
| 2. Core productivity | Tasks, reminders + worker, notifications, calendar, journal, goals & habits, live dashboard | **Done** |
| 3. AI intelligence | Assistant with tool calling and approvals, day planning, weekly review, memory, daily briefing | **Done** |
| 4. Google integrations | OAuth, Gmail, two-way Google Calendar sync, approval-gated sending | **Done** (verified against real Google) |
| 5. Automation | Workflow engine, scheduled runs, approval and question gates, run history; Weekly review, Daily planning, Email follow-up, Goal planning | **In progress** (all four workflows done; the permissions page is next) |
| 6. Polish | Accessibility, performance, RLS, export, E2E tests | Planned |

Modules that aren't built yet appear in the sidebar marked **Soon** and open an honest
"not available yet" page. Nothing in the UI pretends to work.

## Stack

- **Frontend** — Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS v4,
  shadcn/ui (Radix), Lucide, TanStack Query, next-themes.
- **Backend** — Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async) + asyncpg, Alembic.
- **Data** — PostgreSQL 16 with pgvector, Redis 7 (both via Docker Compose).

## Repository layout

```
backend/            FastAPI app (app/), Alembic migrations, pytest suite
  app/core/         config, logging, errors, security, CSRF + request middleware, rate limiting
  app/db/           engine/session, declarative base + mixins
  app/models/       SQLAlchemy models
  app/schemas/      Pydantic request/response models
  app/repositories/ data access (always scoped by user_id)
  app/services/     business logic
  app/api/v1/       thin HTTP routers
frontend/           Next.js app
  src/app/          routes: (auth) login/signup, onboarding, (app) shell + pages
  src/components/   ui/ (shadcn), shell/, settings/, common/
  src/lib/          API client, time helpers, query client
  src/types/        api.gen.ts generated from the backend's OpenAPI schema
docs/               PLAN.md, API.md
docker-compose.yml  Postgres (pgvector) + Redis
```

## Local development

Prerequisites: Docker Desktop, Node 20+, Python 3.12+, [uv](https://docs.astral.sh/uv/).

```bash
# 1. Configuration
cp .env.example .env
# then set SECRET_KEY to a random value:
python -c "import secrets; print(secrets.token_urlsafe(48))"

# 2. Database + Redis
docker compose up -d --wait

# 3. Backend (http://localhost:8000, docs at /api/docs)
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000

# 4. Worker, in another terminal (delivers reminders and notifications, purges old conversations)
cd backend
uv run python -m app.worker

# 5. Frontend (http://localhost:3000), in another terminal
cd frontend
npm install
npm run dev
```

**For everyday use, run the production build, not `npm run dev`.** The dev server compiles each
page on first visit and adds debugging overhead: page switches measured 130–600 ms (seconds right
after a restart or an edit) against 20–110 ms for the production build.

```bash
cd frontend
npm run build      # again after pulling changes
npm run start      # http://localhost:3000 (add -- -p 3001 for another port)
```

The worker is a small asyncio loop that polls every `WORKER_POLL_SECONDS` for due reminders,
claims them with `FOR UPDATE SKIP LOCKED` (so several workers can run safely), creates in-app
notifications, and pushes them to open browser tabs over Redis pub/sub and Server-Sent Events.
Reminders are stored in Postgres, so nothing is lost if the worker or backend restarts: a reminder
that came due while the worker was down fires once when it comes back (marked "delivered late" if
more than 15 minutes overdue). Recurring reminders skip occurrences missed during downtime rather
than firing a burst. The same worker runs automations: it starts scheduled workflows and picks up
queued runs within about two seconds (see [Automations](#automations)).

Open http://localhost:3000, create an account and go through onboarding.

The first `docker compose up` runs `backend/scripts/init-db.sql`, which enables the `vector` and
`citext` extensions and creates the `autolife_test` database used by the test suite.

### Database migrations

```bash
cd backend
uv run alembic revision --autogenerate -m "describe change"   # after editing models
uv run alembic upgrade head
uv run alembic check                                          # fails if models and migrations drift
```

### Tests and checks

```bash
cd backend && uv run pytest            # needs docker compose services running
cd backend && uv run ruff check . && uv run ruff format --check .
cd frontend && npm run typecheck && npm run lint && npm run build
```

### Regenerating frontend API types

With the backend running:

```bash
cd frontend && npm run gen:api
```

## Environment variables

All configuration lives in the repo-root `.env` (template: [`.env.example`](.env.example)).
The backend reads it via pydantic-settings; `next.config.ts` loads it for the frontend.

| Variable | Used by | Purpose |
|---|---|---|
| `APP_ENV` | backend | `development`, `test` or `production`. Production disables `/api/docs`. |
| `APP_BASE_URL` | backend | Public URL of the web app. |
| `BACKEND_URL` | frontend | Where Next.js proxies `/api/*`. |
| `LOG_LEVEL` | backend | Python log level. |
| `SECRET_KEY` | backend | Keys the HMAC of stored session tokens. **Required**; placeholder values are rejected. Rotating it signs everyone out. |
| `COOKIE_SECURE` | backend | HTTPS-only cookies. Always on when `APP_ENV=production`, whatever this says. |
| `TRUSTED_PROXIES` | backend | IPs/CIDRs allowed to set `X-Forwarded-For` (default `127.0.0.1,::1`, the Next.js server). Add your load balancer in production so rate limits and the audit log see real client IPs. |
| `SESSION_TTL_DAYS` | backend | Sliding session lifetime. |
| `DATABASE_URL` / `TEST_DATABASE_URL` | backend | `postgresql+asyncpg://…` connection strings. |
| `REDIS_URL` / `TEST_REDIS_URL` | backend, worker | Redis for rate limiting and real-time notification fan-out. |
| `RATE_LIMIT_AUTH_PER_MINUTE` | backend | Login/signup attempts per minute (login per IP allows 3×). |
| `WORKER_POLL_SECONDS` | worker | How often the worker checks for due reminders (default 15). |
| `AI_PROVIDER` | backend | `none` (default), `anthropic` or `openai` (any OpenAI-compatible server, including Ollama). |
| `AI_MODEL` | backend | Model id. Defaults to `claude-opus-5-5` for `anthropic`; required for `openai`. |
| `AI_EFFORT` | backend | Claude effort level (`low` … `max`, default `medium`). |
| `AI_MAX_OUTPUT_TOKENS` / `AI_MAX_TOOL_ROUNDS` | backend | Per-round output cap (16000) and model rounds per message (8). |
| `AI_REQUEST_TIMEOUT_SECONDS` | backend | Per-request timeout (120). Raise it for slow local models. |
| `ANTHROPIC_API_KEY` | backend | Optional: without it the Anthropic SDK uses its normal credential chain (e.g. `ant auth login`). |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | backend | Key (not needed for Ollama) and base URL (`http://localhost:11434/v1` for Ollama). |
| `OPENAI_REASONING_EFFORT` | backend | Optional `reasoning_effort` for OpenAI-compatible models. Set `none` for local reasoning models (e.g. Qwen 3.5) so they answer without minutes of hidden "thinking". |
| `AI_USER_URLS_ALLOW_PRIVATE` | backend | May a user's own model URL be a private/localhost address? Default: yes in development, no in production. |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | backend | Google OAuth client. Optional; without it Google features show "requires setup". |
| `GOOGLE_REDIRECT_URI` | backend | Defaults to `{APP_BASE_URL}/api/v1/integrations/google/callback`. |
| `TOKEN_ENCRYPTION_KEY` | backend | Fernet key(s) encrypting stored Google tokens and users' AI API keys; comma-separate to rotate (newest first). |
| `GOOGLE_CALENDAR_SYNC_MINUTES` | worker | Background Google Calendar pull interval (default 1). |

## AI assistant

The assistant is optional: everything else works without a model. There are two ways to give
AutoLife a model, and every AI feature (assistant, daily briefing, email summaries) uses the first
one that applies:

1. **The user's own model** (Settings → AI model, "bring your own model"). Each user picks
   Ollama, OpenAI, Claude, Gemini or any OpenAI-compatible API (OpenRouter, Groq, LM Studio,
   vLLM…), enters the model name and, where needed, an API key or server URL, presses **Test
   connection** and saves. Keys are Fernet-encrypted with `TOKEN_ENCRYPTION_KEY` (so it must be set
   for key-based providers) and never sent back to the browser, only a hint like `…abcd`. A user's
   own model never falls back to the server's credentials. Gemini goes through Google's
   OpenAI-compatible endpoint.
2. **The server's model** from `.env` (below), shared by every user who hasn't set their own.

**Ollama and a deployed server.** AutoLife's backend makes the model calls, so `localhost` means
the *server*, not the user's computer. Locally that is the same machine and
`http://localhost:11434/v1` just works. On a deployed server, a user must expose their Ollama with
a tunnel (Cloudflare Tunnel, ngrok…) and enter its `https://…/v1` address. In production, URLs
that resolve to private, loopback or link-local addresses are refused (checked on save and again
on each use) so users can't make the server call internal services; plain `http` is refused too.
Override with `AI_USER_URLS_ALLOW_PRIVATE` only for a single-user or trusted-network install.

Tested live: the connection test and saving with Ollama (`qwen3.5:4b`). OpenAI, Claude and Gemini
with user keys go through the same adapters but **have not been run against those services** (no
keys were available).

Server model settings:

- **Claude** (recommended): `AI_PROVIDER=anthropic` and either `ANTHROPIC_API_KEY` or a signed-in
  Anthropic CLI (`ant auth login`). Uses adaptive thinking, prompt caching, server-side refusal
  fallbacks and streamed tool calls.
- **Local model with Ollama** (free): `AI_PROVIDER=openai`, `OPENAI_BASE_URL=http://localhost:11434/v1`,
  `AI_MODEL=<a model with tool support>`. Start Ollama with a context window large enough for the
  ~4.5k-token system prompt and tool list, e.g. `OLLAMA_CONTEXT_LENGTH=32768 ollama serve`.
  Ollama's 4096-token default silently truncates the prompt.

**What has been tested live:** the OpenAI-compatible adapter against Ollama with `qwen3.5:4b` (an
electricity-bill reminder created through an approval card, and day planning). The Anthropic
adapter is covered by unit tests of its message conversion but **has not been run against the live
Claude API** (no credentials were available during development). The agent loop, risk policy,
approvals and failure reporting are tested against a scripted fake provider (`tests/fake_llm.py`).

How it works (`backend/app/ai/`):

- `provider.py` + `anthropic_provider.py` / `openai_compat.py`: one streaming interface over both
  APIs. Conversation history is append-only (Claude's raw assistant content is replayed verbatim),
  and per-message context (time, timezone, relevant memories) travels with the user message, so the
  system prompt and tool list stay byte-identical and cacheable.
- `tools/catalog.py`: 26 tools, each with a Pydantic argument model, a risk level and a preview.
  Tools call the same services as the REST API under the signed-in user, so they cannot reach
  another user's data.
- `executor.py`: validates arguments, applies the risk policy, creates approvals, runs the tool in a
  savepoint and records a `tool_executions` row for every call. Failures go back to the model as
  errors, and the system prompt forbids claiming an action that did not succeed.
- `orchestrator.py`: the bounded tool loop, streamed to the browser as server-sent events.
- Approved actions run from `/approvals/{id}/approve`, which re-validates the stored payload first.
- Conversations are deleted after the retention period chosen in Settings (default 90 days) by the
  worker's hourly housekeeping. Memories stay until you delete them.

## Google integrations (Gmail and Google Calendar)

> **Status: built and tested against an in-process fake of Google's APIs
> (`backend/tests/fake_google.py`), not yet against real Google.** No Google credentials were
> available during development. Expect to verify the flow once with your own OAuth client.

### Setup (Google Cloud Console)

1. Create a project at <https://console.cloud.google.com/>.
2. **APIs & Services → Library**: enable the **Gmail API** and the **Google Calendar API**.
3. **OAuth consent screen** (Google Auth Platform → Branding / Audience / Data access):
   user type **External**, app name and support email; add the scopes `openid`, `.../auth/userinfo.email`,
   `.../auth/gmail.readonly`, `.../auth/gmail.send` and `.../auth/calendar.events`. While the app is in
   **Testing**, add your Google account under **Test users** (only test users can sign in).
4. **Credentials → Create credentials → OAuth client ID**: type **Web application**, authorised
   redirect URI `http://localhost:3000/api/v1/integrations/google/callback` (or your
   `APP_BASE_URL` + `/api/v1/integrations/google/callback`).
5. Put the client ID and secret in `.env` as `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`, generate
   `TOKEN_ENCRYPTION_KEY` (command in `.env.example`), and restart the API and the worker.
6. In the app: **Settings → Connections**, choose Gmail and/or Calendar, **Connect with Google**.

Gmail's read scope is a Google *restricted* scope: a public (non-testing) app needs Google's
verification and a security assessment. For personal use, keep the app in Testing mode; note that
Google expires refresh tokens of Testing-mode apps after 7 days, after which the app shows
"Reconnect".

### How it works

- **OAuth** (`app/integrations/google/oauth.py`, `app/services/integrations.py`): authorization code
  flow with PKCE and offline access. The `state` is single-use, stored in Redis for 10 minutes and
  bound to the user who started it. Access and refresh tokens are encrypted with Fernet in
  `oauth_credentials` and refreshed on the server; they are never sent to the browser or to the
  model. Each feature asks only for its own scopes, and features the user unticks on Google's screen
  are reported as not granted. A revoked or expired grant marks the account "Reconnect". Disconnect
  revokes the token at Google and deletes it.
- **Gmail** (`app/services/email.py`): Gmail stays the source of truth (no mail is copied into the
  database). The inbox, "needs reply" (latest message from someone else, not automated or a mailing
  list), search, thread view that renders the email's HTML in a sandboxed frame
  (no scripts, remote images blocked until you allow them; the assistant only ever sees plain text),
  attachments (download, with inline images shown in the message), AI thread summaries (cached in Redis for 7 days), email → task and follow-up reminders.
  **Sending always goes through an approval** that shows the sender, recipients, subject and the full
  body. That holds for the Email page and for the assistant (`send_email` is a consequential tool).
  Email content reaches the model marked as untrusted data.
- **Google Calendar** (`app/services/google_calendar.py`): the primary calendar is pulled into
  `calendar_events` (`source = google`) with incremental sync tokens, every
  `GOOGLE_CALENDAR_SYNC_MINUTES` (default 1) in the worker, right after connecting, and on **Sync now**.
  While Calendar or Home is open, the app also checks on focus and every minute and refreshes when
  something changed, so changes made in Google appear within about a minute. (Instant push needs
  Google webhooks, which require a public HTTPS URL, so it isn't possible on localhost.) An expired
  token triggers a full resync that also removes events deleted at Google (30 days back onward).
  Recurring events keep their RRULE; moved and cancelled occurrences are handled. Editing or
  deleting a Google event in AutoLife writes to Google **first** and changes the local copy only if
  Google accepted it; colour and reminders stay AutoLife-only. New events can be created in Google
  Calendar by choosing it in the event dialog. The assistant still can't change existing events
  without your approval.

## Automations

**Automations** runs built-in multi-step workflows for you, by hand (**Run now**) or on a weekly
schedule in your timezone (for example "Weekdays at 08:30").

| Workflow | What it does | Needs |
|---|---|---|
| Weekly review | Collects the week (tasks done and overdue, calendar load, habits, goals, journal), writes insights with your AI model and saves a Markdown report. | Nothing; without an AI model, or when it's unreachable, the report has numbers only. |
| Daily planning | Reads today's calendar and tasks and proposes focus blocks in your free time. Each block is an approval; nothing touches your calendar until you approve it, and blocks that clash with existing events are dropped. | Nothing; without an AI model it plans by priority. |
| Email follow-up | Finds emails waiting on your reply, drafts answers, and sends each one only after you approve the exact text. Email content is treated as untrusted data in the prompt. | An AI model and Gmail. |
| Goal planning | For one goal (start it from Automations or **Plan with AI** on a goal): may ask up to three questions first (answer or skip), then proposes milestones and tasks with deadlines up to the target date, plus a recurring weekly focus session at a time that's free in your calendar. Plan and sessions are separate approvals. Progress then follows the goal's milestones and tasks. | An AI model. Runs on demand only, one run per goal at a time. |

How runs work (`backend/app/automation/`):

- A run is a list of steps stored in `automation_runs` / `automation_run_steps`. The worker claims
  queued runs (`FOR UPDATE SKIP LOCKED`), executes one step at a time and stores each step's status,
  so progress survives restarts and the page shows it live.
- A step can also ask you questions; the run waits (it never times out on its own) and the step
  runs again with your answers once you reply or skip.
- A step that proposes changes creates ordinary approvals linked to the run (`automation_run_id`).
  The run waits; when you've decided on all of them it resumes on its own. Cancelling a run
  withdraws its pending proposals, so nothing is carried out afterwards.
- Temporary errors (AI rate limits or timeouts, Google 5xx) are retried once; anything else fails
  the run with the real reason. Every finished, failed or waiting run sends a notification that
  links to it.
- A run whose worker died is re-queued after 20 minutes. A schedule missed while the worker was down
  runs once when it comes back, not once per missed slot. Changing your timezone moves schedules.

## How the modules fit together

- **Time**: task due dates, journal days and habit check-ins are calendar dates in the user's
  timezone. Reminders and events are instants (UTC) plus the timezone they were created in, so
  recurring ones stay at the same local time across daylight-saving changes.
- **Recurrence**: tasks, reminders and events share one RFC 5545 RRULE implementation
  (`app/core/recurrence.py`). Completing a recurring task creates the next one; recurring events are
  expanded on read, and single occurrences can be removed.
- **Links**: an event's reminder is a normal reminder kept in sync with the event; tasks and habits
  can belong to a goal, and goal progress is computed from its milestones and tasks.
- **Today overview** (`GET /api/v1/today`): one call that gathers today's events, due and overdue
  tasks, next reminders, habits, active goals and free time. It powers the home dashboard; the
  assistant's planning tools use a richer version (`app/services/planning.py`).
- **Activity**: every change is written to `activity_logs` with the actor (`user` or `assistant`). Settings → Security shows only sign-in and session events.

## Security model

- **Sessions**: opaque random token in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` in production).
  Only an HMAC of the token is stored, so a database leak does not leak usable sessions. Sessions can
  be listed and revoked; changing the password revokes all other sessions.
- **CSRF**: double-submit token. Every non-GET `/api` request must send `X-CSRF-Token` matching the
  `autolife_csrf` cookie.
- **Same-origin API**: the browser only talks to Next.js, which proxies `/api/*` to FastAPI. No tokens
  or secrets are ever exposed to client JavaScript.
- **Passwords**: Argon2id with automatic rehash on login; timing-equalised for unknown emails.
- **Rate limiting**: Redis fixed-window limits on signup, login (per IP and per email) and password
  change. If Redis is down the limiter fails open and logs an error. The client IP comes from
  `X-Forwarded-For` only when the request arrives from a `TRUSTED_PROXIES` address, so behind the
  Next.js proxy each visitor gets their own bucket and nobody can lock everyone out.
- **Request size**: bodies over 2 MiB are refused (413).
- **Outbound requests to user-supplied URLs** (own AI model): in production, private, loopback,
  link-local and reserved addresses are refused when saved *and* at connect time (the connection
  goes to the exact address that was checked, which defeats DNS rebinding).
- **Email content** is untrusted: HTML is stripped of active content and shown in a sandboxed
  frame without scripts; links open with `noopener` so a page can't take over the reader; remote
  images are blocked until allowed; attachments download unless they're plain images.
- **Browser headers**: `X-Frame-Options: DENY`, a CSP that forbids framing, plugins, `<base>`
  changes and off-site form posts, `nosniff`, a strict referrer policy and, in production, HSTS.
  The login page only redirects to same-site paths.
- **Local services**: Docker publishes Postgres and Redis on `127.0.0.1` only, so other devices
  on your network can't reach them. In production use managed services with passwords/TLS.
- **Ownership**: every personal table carries `user_id` with `ON DELETE CASCADE`; repositories always
  filter by it. Account deletion removes all of a user's data, revokes AutoLife's Google access
  and clears cached email.
- **Audit log**: sign-ins, failed sign-ins, password changes, session revocations and settings changes
  are recorded in `activity_logs` and visible under Settings → Security.

## API

Interactive docs: http://localhost:8000/api/docs (non-production). Summary in
[`docs/API.md`](docs/API.md).

## Deployment

Deployment guidance (container images, managed Postgres/Redis, HTTPS cookies) will be written in
Stage 6. Key production settings today: `APP_ENV=production` (forces secure cookies), a strong
`SECRET_KEY`, `TRUSTED_PROXIES` including your load balancer, the frontend's `BACKEND_URL`
pointing at the API's internal address, and the frontend served with `npm run build && npm run
start` (never `npm run dev`).

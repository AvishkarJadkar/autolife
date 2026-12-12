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
| 4. Google integrations | OAuth, Gmail, Google Calendar | Next |
| 5. Automation | Workflow engine, approvals, history | Planned |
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

The worker is a small asyncio loop that polls every `WORKER_POLL_SECONDS` for due reminders,
claims them with `FOR UPDATE SKIP LOCKED` (so several workers can run safely), creates in-app
notifications, and pushes them to open browser tabs over Redis pub/sub and Server-Sent Events.
Reminders are stored in Postgres, so nothing is lost if the worker or backend restarts: a reminder
that came due while the worker was down fires once when it comes back (marked "delivered late" if
more than 15 minutes overdue). Recurring reminders skip occurrences missed during downtime rather
than firing a burst.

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
| `COOKIE_SECURE` | backend | `true` in production (HTTPS-only cookies). |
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

## AI assistant

The assistant is optional: everything else works without a model, and the Assistant page explains
how to connect one. Model access is configured only on the server; keys never reach the browser.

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
- `tools/catalog.py`: 23 tools, each with a Pydantic argument model, a risk level and a preview.
  Tools call the same services as the REST API under the signed-in user, so they cannot reach
  another user's data.
- `executor.py`: validates arguments, applies the risk policy, creates approvals, runs the tool in a
  savepoint and records a `tool_executions` row for every call. Failures go back to the model as
  errors, and the system prompt forbids claiming an action that did not succeed.
- `orchestrator.py`: the bounded tool loop, streamed to the browser as server-sent events.
- Approved actions run from `/approvals/{id}/approve`, which re-validates the stored payload first.
- Conversations are deleted after the retention period chosen in Settings (default 90 days) by the
  worker's hourly housekeeping. Memories stay until you delete them.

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

## Security model (Stage 1)

- **Sessions**: opaque random token in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` in production).
  Only an HMAC of the token is stored, so a database leak does not leak usable sessions. Sessions can
  be listed and revoked; changing the password revokes all other sessions.
- **CSRF**: double-submit token. Every non-GET `/api` request must send `X-CSRF-Token` matching the
  `autolife_csrf` cookie.
- **Same-origin API**: the browser only talks to Next.js, which proxies `/api/*` to FastAPI. No tokens
  or secrets are ever exposed to client JavaScript.
- **Passwords**: Argon2id with automatic rehash on login; timing-equalised for unknown emails.
- **Rate limiting**: Redis fixed-window limits on signup, login (per IP and per email) and password
  change. If Redis is down the limiter fails open and logs an error.
- **Ownership**: every personal table carries `user_id` with `ON DELETE CASCADE`; repositories always
  filter by it. Account deletion removes all of a user's data.
- **Audit log**: sign-ins, failed sign-ins, password changes, session revocations and settings changes
  are recorded in `activity_logs` and visible under Settings → Security.

## API

Interactive docs: http://localhost:8000/api/docs (non-production). Summary in
[`docs/API.md`](docs/API.md).

## Deployment

Deployment guidance (container images, managed Postgres/Redis, HTTPS cookies) will be written in
Stage 6. Key production settings today: `APP_ENV=production`, `COOKIE_SECURE=true`, a strong
`SECRET_KEY`, and the frontend's `BACKEND_URL` pointing at the API's internal address.

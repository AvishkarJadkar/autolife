# API reference (v1)

Base path: `/api/v1`. JSON in and out. Authentication is a session cookie set by `signup`/`login`.
All non-GET requests require the `X-CSRF-Token` header (value of the `autolife_csrf` cookie;
`GET /auth/csrf` issues one).

Errors always look like:

```json
{ "error": { "code": "invalid_credentials", "message": "Incorrect email or password", "details": null } }
```

`validation_error` responses carry `details: [{ "field": "email", "message": "…" }]`.

## Health

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Database and Redis checks. 503 when degraded. |

## Auth

| Method | Path | Body | Description |
|---|---|---|---|
| GET | `/auth/csrf` | — | Returns `{csrf_token}` and sets the CSRF cookie. |
| POST | `/auth/signup` | `email, password (10–128), display_name, timezone?` | Creates the account and signs in. 409 `email_taken`. |
| POST | `/auth/login` | `email, password` | Signs in. 401 `invalid_credentials`, 429 `rate_limited`. |
| POST | `/auth/logout` | — | Revokes the current session. |
| GET | `/auth/me` | — | Current user with `profile` and `preferences`. |
| POST | `/auth/change-password` | `current_password, new_password` | Revokes all other sessions. |
| GET | `/auth/sessions` | — | Active sessions; `current: true` marks this one. |
| DELETE | `/auth/sessions/{id}` | — | Revoke one of your sessions. |
| POST | `/auth/sessions/revoke-others` | — | Revoke every session except this one. |
| POST | `/auth/verify-email` | `token` | Confirms the address from a verification link. Works signed out; 400 `invalid_token` if tampered, expired or for another address. |

`/auth/me` (and every response that returns the user) includes `email_verified` and
`email_delivery_available` (SMTP configured on this server).

## Me

| Method | Path | Body | Description |
|---|---|---|---|
| PATCH | `/me/profile` | any of `display_name, timezone, locale, lifestyle, focus_areas, work_start, work_end` | Partial update. `null` clears `lifestyle`/working hours. |
| PATCH | `/me/preferences` | any of `theme, week_starts_on, time_format, notify_in_app, notify_browser, notify_email, daily_briefing, ai_autonomy` | Partial update. Turning `notify_email` on needs SMTP (400 `email_unavailable`) and a confirmed address (400 `email_unverified`). |
| POST | `/me/email/verification` | — | Emails a confirmation link (3 per hour). 400 `already_verified`, `email_unavailable` or `email_send_failed`. |
| GET | `/me/export` | — | ZIP of all your data (JSON per table, journal as Markdown, manifest). Never includes password hashes, session or OAuth tokens or encrypted keys. 5 per hour. |
| POST | `/me/onboarding/complete` | — | Idempotent. |
| GET | `/me/activity?scope=all\|security` | — | Latest 50 audit events; `security` returns only `auth.*` events. |
| DELETE | `/me` | `password, confirm: "DELETE"` | Permanently deletes the account and all data. |

### AI model ("bring your own model")

| Method | Path | Body | Description |
|---|---|---|---|
| GET | `/me/ai` | — | `{server: {available, provider, model}, active: user\|server\|none, own, private_urls_allowed}`. `own` never contains the key, only `has_api_key` and `api_key_hint`. |
| PUT | `/me/ai` | `provider: ollama\|openai\|anthropic\|gemini\|custom, model, base_url?, api_key?, clear_api_key?, disable_thinking?` | Save your model. Omit `api_key` to keep the saved one (same provider only). `base_url` is required for `ollama`/`custom`; unsafe URLs → 422 `unsafe_model_url`. 30 per 10 min. |
| DELETE | `/me/ai` | — | Go back to the server's model. |
| POST | `/me/ai/test` | same as PUT | Sends a tiny prompt with these settings (nothing saved) → `{ok, message, latency_ms}`. 10 per 10 min. |

## Today

| Method | Path | Description |
|---|---|---|
| GET | `/today` | Snapshot of the user's day: `events`, `tasks` (due today + overdue), `task_counts`, `reminders` (next 24h), `reminders_needing_attention`, `habits`, `goals` (active, up to 4), `free_slots`, `free_minutes`, `journaled_today`. |

## Tasks

Due dates (`due_date`, `due_time`) are wall-clock values in the user's timezone.
`recurrence_rule` is an RRULE body such as `FREQ=WEEKLY;BYDAY=MO` (FREQ must be DAILY, WEEKLY,
MONTHLY or YEARLY; `DTSTART`/`BYHOUR`/`BYMINUTE`/`BYSECOND` are rejected).

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/tasks` | `view=today\|upcoming\|all\|overdue\|completed`, `q`, `priority`, `tag`, `category`, `goal_id`, `due_from`, `due_to`, `limit`, `offset` | Returns `{items, total}`. `today` includes overdue. |
| GET | `/tasks/counts` | — | Count per view. |
| GET | `/tasks/facets` | — | Tags and categories in use. |
| POST | `/tasks` | `title`, `description?`, `priority?`, `due_date?`, `due_time?`, `category?`, `tags?`, `recurrence_rule?`, `goal_id?`, `subtasks?: string[]` | Recurring tasks need a due date. |
| GET/PATCH/DELETE | `/tasks/{id}` | partial `TaskUpdate` | Delete is soft. |
| POST | `/tasks/{id}/complete` | — | Returns `{task, next_task}`; `next_task` is the next occurrence for recurring tasks. |
| POST | `/tasks/{id}/reopen` | — | |
| POST | `/tasks/{id}/subtasks` | `title` | Returns the task. |
| PATCH/DELETE | `/tasks/{id}/subtasks/{sid}` | `title?`, `done?` | Returns the task. |

## Reminders and notifications

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/reminders` | `view=upcoming\|attention\|completed\|all` | `attention` = fired, not yet marked done. |
| POST | `/reminders` | `title`, `remind_at` (ISO with offset), `notes?`, `category?`, `recurrence_rule?`, `task_id?` | One-time reminders can't be in the past. |
| GET/PATCH/DELETE | `/reminders/{id}` | partial | Changing the time reactivates a finished reminder. Event reminders only allow `notes`/`category` (400 `managed_by_event`). |
| POST | `/reminders/{id}/snooze` | `minutes` or `until` | |
| POST | `/reminders/{id}/complete` | — | Ends a recurring series. |
| GET | `/notifications` | `unread_only`, `limit` | `{items, unread_count}`. |
| POST | `/notifications/{id}/read`, `/notifications/read-all` | — | |
| GET | `/notifications/stream` | — | Server-Sent Events; `event: notification` with a `NotificationOut` payload; heartbeat every 20s. |

## Calendar

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/calendar/occurrences` | `start`, `end` (ISO with offset, ≤100 days) | Expanded occurrences of single and recurring events. |
| POST | `/calendar/events` | `title`, `start_at`, `end_at`, `all_day?`, `recurrence_rule?`, `location?`, `description?`, `color?`, `remind_minutes_before?`, `task_id?`, `calendar?` (`local` \| `google`) | Returns `{event, conflicts}`. Conflicts never block saving. `calendar: "google"` creates it in Google Calendar first (`409 google_not_connected` without Calendar access). |
| GET/PATCH/DELETE | `/calendar/events/{id}` | partial | PATCH also returns `{event, conflicts}`; edits apply to the whole series. For Google events, changes to time and details are written to Google first; if Google refuses, nothing changes locally (`502 google_error`). |
| POST | `/calendar/events/{id}/exclude` | `occurrence_start` | Removes one occurrence of a recurring event. |
| POST | `/calendar/conflicts` | `start_at`, `end_at`, `exclude_event_id?` | Timed occurrences overlapping the range (all-day events don't count). |
| GET | `/calendar/free-slots` | `date`, `min_minutes=30` | Free blocks within working hours (09:00–18:00 if unset), from now onward. |

## Journal

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/journal` | `q`, `tag`, `date_from`, `date_to`, `limit`, `offset` | Full-text plus substring search. |
| GET | `/journal/tags` | — | |
| GET | `/journal/stats` | `days=30` | `total_entries`, `streak_days`, `mood_by_day`. |
| POST | `/journal` | `content`, `title?`, `entry_date?` (≤ today), `mood? 1–5`, `tags?` | Markdown content. |
| GET/PATCH/DELETE | `/journal/{id}` | partial | |

## Goals and habits

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/goals` | `status=active\|completed\|archived` | Each goal includes `progress` (from milestones + linked tasks, else `manual_progress`). |
| POST | `/goals` | `title`, `description?`, `category?`, `target_date?`, `milestones?: [{title, due_date?}]` | |
| GET/PATCH/DELETE | `/goals/{id}` | partial, `status`, `manual_progress` | Delete unlinks tasks and habits. |
| POST | `/goals/{id}/milestones` | `title`, `due_date?` | |
| PATCH/DELETE | `/goals/{id}/milestones/{mid}` | `title?`, `due_date?`, `done?` | |
| GET | `/habits` | `include_archived` | Each habit includes `streak`, `best_streak`, `done_today`, `period_count`, `history` (35 days). |
| POST | `/habits` | `title`, `frequency=daily\|weekly`, `target_per_period` (weekly, 1–7), `color?`, `goal_id?` | |
| PATCH/DELETE | `/habits/{id}` | partial, `archived?` | Delete removes history. |
| PUT/DELETE | `/habits/{id}/logs/{date}` | — | Check / uncheck a day (idempotent; not in the future). |

## Assistant

The assistant needs a configured model (`AI_PROVIDER`, see README). Without one, `GET /assistant/status`
reports `configured: false`, and the endpoints that call the model return `503 ai_not_configured`.

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/assistant/status` | — | `configured`, `provider`, `model`, `message`. |
| GET | `/assistant/briefing` | `refresh=false` | Model-written daily briefing over today's real data. Cached for 3 hours per user and day. `refresh` is limited to 10 an hour. |
| GET | `/assistant/conversations` | `q?` | Most recent first. `q` searches titles and message text. |
| POST | `/assistant/conversations` | `title?` | |
| GET | `/assistant/conversations/{id}` | — | `messages` (user, assistant, app events), `tool_executions` (with `link` to the record they touched) and `approvals`. |
| PATCH | `/assistant/conversations/{id}` | `title` | |
| DELETE | `/assistant/conversations/{id}` | — | Hard delete. Pending approvals from it expire. Records it created stay. |
| POST | `/assistant/conversations/{id}/messages` | `content` (≤ 8000 chars) | **Server-sent events** (`text/event-stream`), 30 per minute per user. One turn at a time per conversation (`busy` error otherwise). |

Stream events, in order of appearance:

| Event | Data |
|---|---|
| `user_message` | The saved user message. |
| `assistant_start` | A model round begins. |
| `text` | `{text}`, a streamed chunk of the reply. |
| `reset` | A retryable provider error happened mid-round; discard this round's text (it is retried once). |
| `assistant_message` | The saved assistant message for the round (`status`: `ok`, `refused`, `truncated`, `error`). |
| `tool_start` | `{tool_name}` |
| `tool` | `{execution, approval}`. `execution.status` is `succeeded`, `failed`, `invalid` or `approval_required`; with an approval nothing has happened yet. |
| `error` | `{code, message}`, e.g. `ai_timeout`, `ai_rate_limited`, `ai_auth_failed`, `busy`, `tool_rounds_exceeded`. |
| `done` | `{conversation}` |

Tool calls go through the same services and ownership checks as the REST API. Risk policy:
read tools run; reversible changes run only when Settings → Assistant → Autonomy is
"Make reversible changes freely" (otherwise they become approvals); deleting, changing existing
events and applying a day plan always need approval.

## Approvals

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/approvals` | `status?` (`pending`, `executed`, `failed`, `rejected`, `expired`) | Pending approvals expire after 7 days. |
| POST | `/approvals/{id}/approve` | — | Re-validates and runs the action. Returns the approval with `status` `executed` or `failed` (+ `error`). `409 approval_not_pending` if already decided. |
| POST | `/approvals/{id}/reject` | — | Nothing is changed. |

Both decisions are added to the conversation as an app event, so the assistant knows the outcome.
An approval created by an automation run has `automation_run_id` set; deciding the last pending one
resumes that run.

## Automations

`kind` is `weekly_review`, `daily_planning`, `email_followup` or `goal_planning` (on demand only: `schedulable` is false and it needs `{"goal_id"}`).

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/automations` | — | The built-in workflows with their schedule, next run, last run and `blocked_reason` (e.g. Gmail not connected). Schedules are off until turned on. |
| PATCH | `/automations/{kind}` | `{enabled?, schedule?: {weekdays: [0-6, Monday = 0], time: "HH:MM"}}` | Turn the schedule on or off, or change it. Times are in the user's timezone. |
| POST | `/automations/{kind}/run` | `{goal_id}` for `goal_planning`, otherwise nothing | `202`: queues a run, returned as in `GET /automations/runs/{id}`. `409 automation_active` if one is already in progress; `400 automation_blocked` if it can't run (reason in the message). Rate-limited to 20 per hour. |
| GET | `/automations/runs` | `kind?`, `limit?` (≤ 100) | Recent runs, newest first. |
| GET | `/automations/runs/{id}` | — | A run with its steps (`pending`, `running`, `waiting`, `succeeded`, `failed`, `skipped`), Markdown `report`, and the approvals it created. Run `status`: `queued`, `running`, `waiting` (for approvals), `succeeded`, `failed`, `cancelled`. |
| POST | `/automations/runs/{id}/answer` | `{answers: [string], skip?: bool}` | For a run with `waiting_for: "input"`: answers in the order of `questions` (blank = no answer), or `skip: true`. The run continues. `409` if it isn't waiting for answers. |
| POST | `/automations/runs/{id}/cancel` | — | Stops the run; its pending approvals are withdrawn (status `expired`). `409` if it has already finished. |

## Permissions and activity

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/permissions` | — | `{autonomy, groups, tools}`: every assistant action with its `label`, `group`, `risk`, the `modes` it may be set to, the `mode` that applies now, its `default_mode`, `custom` and how many approvals are `pending_approvals` for it. |
| PUT | `/permissions/tools/{name}` | `{mode: "auto" \| "ask" \| "off"}` | Set one action. Read actions allow `auto`/`off`; consequential ones (and `propose_schedule`) `ask`/`off`; reversible ones all three. Setting the default removes the override. `off` withdraws that action's pending approvals (status `expired`) and returns `{tool, withdrawn}`. `400 mode_not_allowed`, `404` for unknown or automation-only actions. |
| POST | `/permissions/reset` | — | Removes every override. |
| GET | `/activity` | `category?`, `actor?` (`user`, `assistant`, `system`), `cursor?`, `limit?` (≤ 100, default 50) | The activity log, newest first: `{items, next_cursor}`. Categories: `tasks`, `reminders`, `calendar`, `journal`, `goals`, `memory`, `email`, `approvals`, `automations`, `assistant`, `security`, `settings`. Pass `next_cursor` back as `cursor` for older entries. |

An action turned off can't be used anywhere: the assistant gets an error (and is told up front which actions are off), an approval for it that is somehow still waiting fails with that reason instead of running, and automations that exist to propose it report it in `blocked_reason` and are skipped by the scheduler.

## Memory

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/memories` | `q?`, `status?` (`active`, `proposed`), `kind?` | Returns `{items, proposed_count}`. |
| POST | `/memories` | `content` (≤ 1000), `kind` (`person`, `project`, `preference`, `goal`, `date`, `commitment`, `fact`) | Duplicates (case-insensitive) return the existing memory. |
| PATCH | `/memories/{id}` | `content?`, `kind?` | |
| POST | `/memories/{id}/confirm` | — | Turns an assistant suggestion (`proposed`) into an active memory. |
| DELETE | `/memories/{id}` | — | Permanent. |
| DELETE | `/memories` | — | Forget everything (permanent). |

The assistant only saves an active memory when you ask it to remember something; otherwise it can
only suggest one (`proposed`), which is not used until you keep it. Only active memories relevant to
the current message are sent to the model, never the whole list.

## Integrations (Google)

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/integrations` | — | `{google: {configured, setup_message, redirect_uri, account}}`. `account` has `email`, `features` (`gmail`, `calendar`), `status` (`active`, `reauth_required`), `last_error`, `calendar_synced_at`, `calendar_sync_error`. Never contains tokens. |
| POST | `/integrations/google/connect` | `features` (`gmail`, `calendar`; ≥1) | Returns `{authorization_url}`; the browser navigates there. `503 google_not_configured` / `encryption_not_configured` without server setup. 10 per 10 minutes. |
| GET | `/integrations/google/callback` | `code`, `state` (from Google) | Not called by the app. Redirects to `/settings?tab=connections&google=connected[&missing=gmail,calendar]` or `&google=error&message=…`. |
| DELETE | `/integrations/google` | — | Revokes at Google, deletes stored tokens and synced Google events. `{revoked_at_google}`. |
| POST | `/integrations/google/calendar/sync` | `max_age?` (seconds) | Pull changes now. `{created, updated, removed, skipped, synced_at, fresh}`. With `max_age`, Google isn't called if the last sync is newer (`fresh: true`). 30 Google calls per 10 minutes. |

Errors: `409 google_not_connected` (feature not connected), `409 google_reauth_required` (grant
revoked or expired; reconnect), `502 google_error` / `google_not_found` (Google refused or failed).

## Email (Gmail)

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/email/threads` | `view` (`inbox`, `needs_reply`, `sent`, `all`), `q?` (Gmail search syntax), `page_token?` | `{items, next_page_token, account_email}`; each item has `subject`, `participants`, `snippet`, `last_message_at`, `unread`, `needs_reply`, `gmail_url`. |
| GET | `/email/threads/{id}` | — | Messages with `body` (plain text), `html` (sanitised; render only in a sandboxed frame, or `null`), `attachments` (`part_id`, `filename`, `mime_type`, `size`, `inline`), `sender`, `to`, `cc`, `date`, `is_from_me`. |
| GET | `/email/messages/{message_id}/attachments/{part_id}` | `inline?` | Downloads an attachment (`Content-Disposition: attachment`, `application/octet-stream`). With `inline=true`, PNG/JPEG/GIF/WebP images are served inline (used for images inside an email); other types are still downloads. |
| POST | `/email/threads/{id}/summary` | `refresh?` | AI summary `{text, model, cached}`. Needs an AI provider. 30 per hour. |
| POST | `/email/threads/{id}/task` | `due_date?`, `priority?` | Creates a task titled "Email: subject" with a link to the thread. |
| POST | `/email/send` | `to` (1–20), `cc?`, `subject`, `body`, `reply_to_thread_id?` | **Does not send.** Creates a pending approval showing the full message; approving it sends it. |

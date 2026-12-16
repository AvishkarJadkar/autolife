# Deploying Autolife

Autolife ships as two container images plus Postgres and Redis:

| Piece | Image | Command | Notes |
|---|---|---|---|
| **web** | `frontend/Dockerfile` | `node server.js` | Next.js server. Proxies `/api/*` to the API, so the browser only ever talks to one origin. |
| **api** | `backend/Dockerfile` | `uvicorn app.main:app` (default) | FastAPI. Not exposed publicly, only the web server reaches it. |
| **worker** | `backend/Dockerfile` | `python -m app.worker` | Reminders, automations, Google Calendar sync, notifications. Run at least one. |
| **migrate** | `backend/Dockerfile` | `alembic upgrade head` | One-off on every deploy, before the API and worker start. |
| Postgres 16 | `pgvector/pgvector:pg16` |  | Migrations create the `vector` and `citext` extensions and the row-level security role `autolife_app`. |
| Redis 7 |  |  | Rate limits and live-update fan-out. |

```
Internet ──HTTPS──▶ Caddy ──▶ web :3000 ──/api/*──▶ api :8000 ──▶ Postgres, Redis
                                                      worker ───▶ Postgres, Redis
```

## Option A: one server with Docker Compose

Good for a personal or small-team install on any Linux VM (2 vCPU / 2 GB RAM is plenty). Caddy
in front gets and renews the HTTPS certificate automatically.

**Before you start:** a domain whose DNS `A`/`AAAA` record points at the server, ports 80 and
443 open, and Docker with the Compose plugin installed.

```bash
git clone https://github.com/AvishkarJadkar/autolife.git && cd autolife
cp deploy/production.env.example .env.production
```

Fill in `.env.production`. Every value marked REQUIRED must be set:

```bash
# Run each and paste the output into .env.production
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # POSTGRES_PASSWORD
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # REDIS_PASSWORD
docker run --rm python:3.12-slim sh -c "pip -q install cryptography && python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"   # TOKEN_ENCRYPTION_KEY
```

Then build and start everything:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
docker compose -f docker-compose.prod.yml --env-file .env.production ps
curl https://YOUR_DOMAIN/api/v1/health      # {"status":"ok","checks":{"database":"ok","redis":"ok"}}
```

Open `https://YOUR_DOMAIN`, create your account, and you're running.

What the Compose file sets up for you:

- `APP_ENV=production`: secure-only cookies, HSTS, API docs turned off.
- `migrate` runs `alembic upgrade head` and must succeed before `api` and `worker` start.
- Postgres and Redis are password-protected and reachable only on the private Docker network
  (no published ports).
- `TRUSTED_PROXIES` is the private network, so rate limits see real client addresses while
  nobody outside can fake `X-Forwarded-For`.
- Every service restarts automatically. Data lives in named volumes (`pgdata`, `redisdata`,
  `caddy_data`).

### Day-to-day

| Task | Command (add `-f docker-compose.prod.yml --env-file .env.production` after `docker compose`) |
|---|---|
| Update to the latest code | `git pull && docker compose … up -d --build` (migrations run first, automatically) |
| Logs | `docker compose … logs -f api worker` |
| More API processes | set `WEB_CONCURRENCY=4` in `.env.production`, then `up -d` |
| More workers | `docker compose … up -d --scale worker=3` (safe: workers claim jobs with row locks) |
| Back up the database | `docker compose … exec -T postgres pg_dump -U autolife -Fc autolife > autolife-$(date +%F).dump` |
| Restore a backup | `docker compose … exec -T postgres pg_restore -U autolife -d autolife --clean < FILE.dump` |
| Stop | `docker compose … down` (add `-v` only if you mean to **delete all data**) |

Keep `.env.production` safe and backed up: losing `TOKEN_ENCRYPTION_KEY` means every user must
reconnect Google and re-enter their own AI key; losing `SECRET_KEY` signs everyone out.

## Option B: a container platform or Kubernetes

Use the same two images with managed Postgres 16 (with the `vector` and `citext` extensions
available, as on AWS RDS, Cloud SQL, Azure, Neon, Supabase) and managed Redis 7.

1. **Build the images.** The web image fixes its `/api` proxy target at build time:
   ```bash
   docker build -t REGISTRY/autolife-api:VERSION backend
   docker build -t REGISTRY/autolife-web:VERSION --build-arg BACKEND_URL=http://API_INTERNAL_HOST:8000 frontend
   ```
2. **Configure the backend containers** (api, worker, migrate) with at least:
   `APP_ENV=production`, `APP_BASE_URL=https://YOUR_DOMAIN`, `SECRET_KEY`,
   `TOKEN_ENCRYPTION_KEY`, `DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/DB`
   (add `?ssl=require` for managed databases), `REDIS_URL=rediss://…`, and
   `TRUSTED_PROXIES` covering the web containers and your load balancer. Every other setting is
   documented in [`.env.example`](../.env.example).
3. **Database user:** `DATABASE_URL` must be the user that owns the schema and is allowed to
   create roles (managed services' main user is). The first migration run creates
   `autolife_app`, a role that can't sign in, which the app switches to for row-level security.
4. **Each release:** run the image with `alembic upgrade head` as a one-off job; when it
   succeeds, roll out api, worker and web.
5. **Expose only web** behind your load balancer's HTTPS. Keep api private.
6. **Health checks:** api `GET /api/v1/health` (checks Postgres and Redis); web `GET /login`.
7. **Streaming:** assistant replies and live updates are long-lived streaming responses. Set the
   load balancer's idle timeout to at least 10 minutes and turn off response buffering.

## Option C: your own computer, through Cloudflare Tunnel (free)

For a personal install with no server to rent: the stack runs on a Windows, macOS or Linux
machine with Docker, and Cloudflare Tunnel connects it to your domain. Nothing is opened to the
internet (the tunnel connects outwards), there's no need for a fixed IP, and Cloudflare provides
HTTPS. The site is only up while that machine is on and Docker is running.

**Before you start:** a domain using Cloudflare's nameservers (free plan is enough), and Docker.

1. Fill in `.env.production` as in Option A, with `DOMAIN=` your domain.
2. Cloudflare dashboard → **Networking → Tunnels → Create a tunnel**, choose Cloudflared and name
   it. From the install command it shows (any operating system), copy the token: the text
   starting `eyJ`. Add it to `.env.production` as `TUNNEL_TOKEN=eyJ...`. Treat it like a password.
3. Start the stack with the tunnel instead of Caddy:
   ```bash
   docker compose -f docker-compose.prod.yml -f docker-compose.tunnel.yml --env-file .env.production up -d --build
   ```
   The tunnel shows as **Healthy** in the dashboard within a minute.
4. On the tunnel's **Routes** tab: **Add route → Published application**, subdomain empty, your
   domain, service URL `http://web:3000`. Add a second route with subdomain `www` if you want it.
   Cloudflare creates the DNS records itself; don't add A or CNAME records for those names.
5. In Cloudflare, **SSL/TLS → Edge Certificates → Always Use HTTPS**: on.

Use the same `-f docker-compose.prod.yml -f docker-compose.tunnel.yml --env-file .env.production`
flags for every command in the Day-to-day table. To keep the site up after a restart, set Docker
Desktop to start when you sign in; the containers restart by themselves.

Verified on `autolifeos.in` from a Windows laptop: health check, HTTPS with HSTS, sign-up and
sign-in with secure cookies, tasks, a Weekly review run by the worker, and real visitor addresses
reaching the API's rate limits.

## Google sign-in for Gmail and Calendar (optional)

In Google Cloud Console → Credentials, add the redirect URI
`https://YOUR_DOMAIN/api/v1/integrations/google/callback`, then set `GOOGLE_CLIENT_ID` and
`GOOGLE_CLIENT_SECRET`. While the OAuth app is in Testing mode only listed test users can connect
and must reconnect every 7 days. A public app needs Google's verification for the Gmail scopes.
See the README's Google section for the full setup.

## Production checklist

- [ ] HTTPS only, with the domain in `APP_BASE_URL` (the backend refuses to start in production otherwise)
- [ ] `SECRET_KEY` generated as shown (at least 32 characters; shorter keys are refused in production)
- [ ] Strong, unique `SECRET_KEY`, `TOKEN_ENCRYPTION_KEY`, database and Redis passwords, stored
      in a secrets manager or a file only root can read
- [ ] Postgres and Redis not reachable from the internet
- [ ] At least one worker running (otherwise reminders, automations and Calendar sync stop)
- [ ] Nightly database backups, and a restore you have actually tried
- [ ] `TRUSTED_PROXIES` lists only your own proxies
- [ ] Logs collected somewhere (each request line carries a request id)

## How this was verified

The Compose stack above was run end to end on a workstation with `DOMAIN=localhost` (Caddy's
self-signed certificate) on ports 8080/8443:

- migrations applied from an empty database;
- the worker started;
- `/api/v1/health` was OK through Caddy → web → api;
- HSTS and the security headers were present, and the API docs were hidden.

The full browser suite then passed against it:

```bash
E2E_BASE_URL=https://localhost:8443 E2E_IGNORE_HTTPS_ERRORS=1 npm run test:e2e   # 27 passed
```

To try it yourself, add `HTTP_PORT=8080`, `HTTPS_PORT=8443` and `PUBLIC_PORT_SUFFIX=:8443` to
`.env.production` with `DOMAIN=localhost`. Option C has since run on a real
domain; see that section.

## Troubleshooting

| Problem | Fix |
|---|---|
| `required variable POSTGRES_PASSWORD is missing` | Fill in `.env.production` and pass `--env-file .env.production`. |
| Caddy can't get a certificate | DNS must point at the server and ports 80 and 443 must be reachable from the internet. |
| You can sign in, but are signed out right away | The site isn't on HTTPS: production cookies are secure-only. |
| `migrate` exits with an error | `docker compose … logs migrate`; api and worker wait for it to succeed. |
| Reminders never arrive | `docker compose … logs worker`; make sure the worker service is up. |
| Assistant replies cut off mid-stream | A proxy is buffering or timing out; see *Streaming* above. |

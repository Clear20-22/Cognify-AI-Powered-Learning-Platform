# Production deployment (Masum, N1 / W27)

This repository can deploy the FastAPI backend to Render from its Dockerfile.
Render terminates HTTPS and supports WebSocket connections on web services.
The React frontend may be deployed separately (for example, as a Render static
site). Use the provider's generated `https://` frontend origin in `CORS_ORIGINS`.

## Render backend

1. Push this branch/PR to GitHub. In Render, choose **New → Blueprint**, connect
   the repository, and select `render.yaml`.
2. Before creating the service, set the prompted `MONGODB_URI` to the production
   Atlas connection string, `CORS_ORIGINS` to a JSON array containing only the
   exact frontend origin (for example `["https://cognify.example.com"]`), and
   `GROQ_API_KEY` to the production provider key. Set `GEMINI_API_KEY` only if
   fallback is required. Enter secret values in Render's dashboard; never commit
   them or place them in `render.yaml`. Render generates `SECRET_KEY`.
3. In Atlas **Network Access**, allow the Render outbound IPs for this service
   (or the provider's documented egress range). Avoid `0.0.0.0/0` for a
   production database. The URI must name the intended database user and use
   least-privilege database access.
4. Deploy. Render builds `backend/Dockerfile`, runs exactly one Uvicorn worker,
   and checks `/health`. Confirm that health reports the expected database
   connectivity before enabling user traffic. The service URL is the backend
   origin; configure the frontend's `VITE_API_URL` to that HTTPS URL and rebuild
   the frontend.
5. The API and socket URLs share the same origin. The frontend hook derives
   `wss://` when the configured API URL is HTTPS; allow WebSocket connections
   through any CDN/WAF in front of the service.

The one-instance setting is intentional: active socket fan-out and room locks
are process-local. Do not raise the instance count or Uvicorn worker count until
the Redis adapter (N3) is implemented and deployed. Persistent MongoDB stores
room state across a restart; clients reconnect after the platform restarts the
container.

## Local Docker Compose

`docker compose up --build` starts the backend and frontend. The compose file
loads ignored `backend/.env` when present; `MONGODB_URI` should point to a
reachable database (for local Mongo, run your own Mongo service separately).
Without a database URI, the app uses its documented in-memory demo store. Do not
use the in-memory fallback for production. The frontend's Nginx config supports
HTTP API and health proxying; when accessing live sockets, configure a
WebSocket-capable proxy to the backend's `/ws/` path, or configure the frontend
to connect directly to the backend origin.

## Rollback

Use Render's **Events → Roll back** to redeploy the prior successful image.
Rollback does not revert Atlas data; take and verify a database backup before
schema/data migrations. Recheck `/health`, API login, and a teacher/student
WebSocket session after rollback.

## Operational validation checklist

- [ ] Render health check `/health` is healthy and reports MongoDB connected.
- [ ] A frontend origin outside the `CORS_ORIGINS` allowlist is rejected.
- [ ] A teacher starts a room and an authenticated student joins via WSS.
- [ ] An answer updates the leaderboard and reconnect restores score.
- [ ] No secret appears in repository files, build logs, or public frontend env.
- [ ] Atlas backup/restore drill and recovery point are documented separately (N2).

## Current scope and limits

This contribution supplies deployable configuration and runbook only. It does
not create a hosted Render service, DNS record, custom-domain certificate, or
Atlas backup plan. Those require access to the team's cloud accounts. The managed
service supplies HTTPS at its generated hostname; use a custom domain only after
the team configures DNS and provider certificate validation. MongoDB backup
enablement and a tested restore remain a separate operational task (N2).

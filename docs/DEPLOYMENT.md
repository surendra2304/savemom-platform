# Deployment

## Live (17 Dec 2026)
- Portal: https://savemom-wellness-platform.vercel.app
- API: https://savemom-wellness-platform.vercel.app/api (Swagger /api/docs)
- Source: https://github.com/surendra2304/savemom-platform (Vercel project
  savemom-wellness-platform, team surendra2304s-projects; auto-deploys on
  push to main). Static React build at repo root (index.html + assets/),
  FastAPI serverless at api/index.py, root requirements.txt.
- Demo DB: SQLite in /tmp, ephemeral, reseeded on cold start. For
  production set DATABASE_URL to PostgreSQL in Vercel env vars.

# Deployment Guide

Nothing in this handover is deployed yet — no live URLs exist. The steps below
deploy the full stack. Recommended free/cheap topology: backend + PostgreSQL
on Render/Railway/Fly (Docker), web portal on Vercel/Netlify (static build),
APK built locally with Flutter.

## Option A — Docker Compose (single server / VM)

```bash
cp .env.example .env        # set POSTGRES_PASSWORD + a long JWT_SECRET
docker compose up --build   # db (Postgres 16) + api :8000 + web :80->5173
```

- API: http://localhost:8000 · Swagger: http://localhost:8000/docs
- Portal: http://localhost:5173 (set `VITE_API_URL` to the public API URL
  before building the web image for a real deployment — it is build-time).
- The API container runs `alembic upgrade head` on start, then uvicorn.
- Seed data (2 demo companies + test users) is created automatically on first
  boot if no super admin exists. **Change/remove seeded passwords before any
  real use.**

## Option B — Managed hosting

1. **PostgreSQL:** create a database (Neon/Supabase/Render Postgres). Copy the
   connection string as `DATABASE_URL=postgresql+psycopg://user:pass@host/db`.
2. **Backend:** deploy `backend/` as a Docker web service
   (`backend/Dockerfile`). Env: `DATABASE_URL`, `JWT_SECRET` (≥32 chars),
   `CORS_ORIGINS=https://your-portal-domain`, `PORT` (platform-provided).
   Health check path: `/health`. Swagger will be at `https://<api>/docs`.
3. **Web portal:** deploy `web/` to Vercel/Netlify. Build command
   `npm run build`, output `dist`. Env (build-time):
   `VITE_API_URL=https://<api-domain>`. Employee portal and Super Admin are
   role-gated routes in the same deployment (super admin sees only the
   platform screens); deploy a second copy with the same build if a separate
   super-admin URL is required.
4. **Mobile APK:** see `mobile/README.md` —
   `flutter build apk --release --dart-define=API_URL=https://<api-domain>`.
5. **HTTPS:** provided by the hosting platform / reverse proxy (Caddy/Nginx +
   Let's Encrypt on a VM). Enable automated Postgres backups in the provider
   console (daily snapshot + point-in-time recovery where available).

## Environment variables

See `.env.example`. Never commit a real `.env`; rotate `JWT_SECRET` and all
seeded passwords for production.

## Database migrations

```bash
cd backend
DATABASE_URL=postgresql+psycopg://... alembic upgrade head   # apply
alembic revision --autogenerate -m "describe change"          # new migration
alembic downgrade -1                                          # roll back one
```

Schema: 17 tables — companies, users, attendance, leave_policies,
leave_requests, permission_requests, wellness_goals, wellness_logs,
challenges, challenge_participants, award_rules, awards, notifications,
announcements, holidays, plans, audit_logs. Every company-owned table carries
`company_id`; all queries filter by the JWT's company (tenant isolation).

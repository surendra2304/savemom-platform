# Savemom — Employee Management & Wellness Platform

Multi-company Employee Management & Wellness Platform: Flutter employee app,
React employee + super-admin portals, FastAPI backend, PostgreSQL
(SQLAlchemy 2.0 + Alembic). Attendance, leave, permissions, wellness
(steps/sleep/water/meals/workout, dynamic goals, challenges, leaderboards),
configurable Silver/Gold/Diamond awards with auto-distribution, strict
tenant isolation, RBAC, JWT auth, audit logs, Swagger.

**Figma design:** https://www.figma.com/design/JfpGI3e6RlEAA9m43TynsG
(enable link sharing before submission) · Clickable prototype:
`design/prototype.html` · Design system: `design/DESIGN_SYSTEM.md`

## Live deployment (17 Dec 2026)

- **Web portal:** https://savemom-wellness-platform.vercel.app
- **API:** https://savemom-wellness-platform.vercel.app/api (health: `/api/health`, Swagger: `/api/docs`)
- **Source:** https://github.com/surendra2304/savemom-platform
- Deployed on Vercel (account surendrabtech12321@gmail.com): React portal as
  static build, FastAPI as a Python serverless function (`api/index.py`).
- **Demo database disclosure:** the live demo runs SQLite in `/tmp`
  (ephemeral) and reseeds the two demo companies on cold start — data
  written during a session may reset. Production should set `DATABASE_URL`
  to PostgreSQL (models/Alembic are Postgres-ready); no code change needed.
- Verified live 17 Dec 2026: portal 200, `/api/health` 200, employee and
  super-admin login 200 with the seeded credentials below, `/api/docs` 200.

## Run locally (5 minutes)

```bash
# 1) Backend  (SQLite by default; set DATABASE_URL for PostgreSQL)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
#    API http://localhost:8000 · Swagger http://localhost:8000/docs
#    Seed data (2 companies, all roles) is created on first boot.

# 2) Web portal
cd ../web && npm install && npm run dev     # http://localhost:5173

# 3) Tests
cd ../backend && .venv/bin/python -m pytest tests/ -q    # 23 tests

# 4) Mobile (needs Flutter SDK — see mobile/README.md)
cd ../mobile && flutter create . --project-name savemom_employee_app
flutter build apk --release --dart-define=API_URL=http://10.0.2.2:8000
```

Docker alternative: `docker compose up --build` (Postgres + API + web).
Deployment guide: `docs/DEPLOYMENT.md` · Test report: `docs/TEST_REPORT.md`.

## Test credentials (seeded)

| Role | Email | Password |
|---|---|---|
| Super Admin | superadmin@savemom.example | SuperAdmin@123 |
| Company Admin (Acme) | admin@acme.example | Admin@12345 |
| HR (Acme) | hr@acme.example | Hr@12345678 |
| Manager (Acme) | manager@acme.example | Manager@123 |
| Employee (Acme) | employee@acme.example | Employee@123 |
| Company Admin (Beta) | admin@beta.example | Admin@12345 |
| Employee (Beta) | employee@beta.example | Employee@123 |

Two seeded companies (Acme Wellness Pvt Ltd, Beta Health Labs) prove tenant
isolation: log in as Beta admin and Acme data is invisible (404).

## Structure

```
backend/   FastAPI + SQLAlchemy 2.0 + Alembic (app/main.py, app/models.py, tests/)
web/       React + Vite portal — employee/manager/HR/company-admin views +
           role-gated super-admin routes
mobile/    Flutter employee app source (API-mirroring)
design/    prototype.html (clickable) + DESIGN_SYSTEM.md (+ Figma link above)
docs/      DEPLOYMENT.md, TEST_REPORT.md
docker-compose.yml, .env.example
```

## How key requirements work

- **Tenant isolation:** `company_id` comes from the JWT, never client input;
  every company-scoped query filters by it; cross-tenant IDs return 404.
  Super admin (no tenant) can only use `/super/*`.
- **RBAC:** employee / manager (direct reports) / HR / company admin /
  super admin, enforced per endpoint; self-approval blocked.
- **Dynamic wellness goals:** company/department/individual scope,
  individual > department > company; portal changes reflect in app instantly.
  Defaults: 6,000 steps, 7h sleep, 2,500ml water, 100 kcal, meal reminder
  windows.
- **Wellness data source:** every log is `source=auto` (wearable/health app)
  or `source=manual`, labelled in app, portal, analytics and reports.
- **Awards:** Silver/Gold/Diamond (+custom) rules configured in portal
  (metric, threshold, period, scope, points, optional reward, auto/manual);
  auto-evaluated on wellness log and via "Run auto-distribution"; unique
  (rule, user, period) prevents duplicates; full history + audit.
- **Security:** PBKDF2-SHA256 password hashing (200k iterations), JWT access
  (60m) + refresh (7d), Pydantic validation, pagination/filtering/sorting,
  audit logs for sensitive actions, Swagger/OpenAPI (48 paths).

## Acceptance criteria mapping (brief §9) — honest status

| # | Criterion | Status |
|---|---|---|
| 1 | Super Admin onboards/manages multiple companies | **Met** (API + portal; tested incl. suspend blocking login) |
| 2 | Company manages employees, no cross-company access | **Met** (tested tenant isolation) |
| 3 | Employees check in/out, leave + permissions, track status | **Met** (backend + portal + Flutter source; tested) |
| 4 | Managers/HR approve or reject | **Met** (tested; notifications sent) |
| 5 | Wellness goals configured dynamically, reflected in app | **Met** in API/portal/app code (tested API reflection; on-device app unverified) |
| 6 | Wellness progress, challenges, historical reports | **Met** (rings, score, challenges, leaderboard, history, CSV) |
| 7 | Silver/Gold/Diamond configured, auto-distributed, viewed | **Met** (tested auto-issue of all 3 tiers, no duplicates) |
| 8 | Award history, rules, admin actions recorded securely | **Met** (history + audit logs) |
| 9 | All three apps integrated with deployed backend | **Partial** — web portal + API deployed live (URLs above) on the same API contract; Flutter source integrates with the same contract but the APK is not built / not device-verified |
| 10 | Figma, APK, live URLs, source, docs, test reports delivered | **Partial** — Figma file created (link above; link sharing still to enable), live URLs + source + docs + test report delivered; **APK not delivered** (see gaps) |

## Known gaps (not faked)

1. **Live demo DB is ephemeral** — deployed on Vercel with SQLite in `/tmp`,
   reseeded on cold start (see Live deployment). PostgreSQL via
   `DATABASE_URL` is the production path.
2. **APK not built** — no Flutter/Android SDK on the build machine; complete
   Flutter source + build instructions delivered instead. No physical-device
   testing done.
3. **Wearable sync** — `health` package declared and `source=auto` pipeline
   works end-to-end via API, but Health Connect/HealthKit permission setup
   and on-device sync are unverified.
4. **PostgreSQL not executed here** — models/migrations are Postgres-ready
   (`DATABASE_URL=postgresql+psycopg://…`, compose file included) but local
   verification ran on SQLite (no Docker/Postgres available).
5. **Figma fidelity** — real file with design system, 8 mobile + 14 portal
   screens and flows, at mid-fidelity; Figma prototype links not wired
   (clickable HTML prototype provided); link sharing must be enabled by the
   file owner. Design was not put through a separate pre-implementation
   review round in this handover.
6. **Email/push notifications** — in-app notifications implemented; email
   delivery and push (FCM) not wired. Company invite link is a placeholder
   token. Meal/workout reminders are configurable windows, not scheduled
   push notifications.
7. Super Admin is a role-gated section of the same web deployment (separate
   deployment possible from the same build — see deployment guide).

# Integrated HR Management System
Classification: Business Platform. A working web app for the core HR cycle.

Live: https://hr-management-system-zk17.onrender.com/

## What it does
- Employees with department, title, salary and an annual leave balance.
- Leave requests (annual, unpaid, sick) with overlap detection. Approval is admin-only and checks the annual balance.
- Attendance check-in and check-out, once per day.
- Recruitment: job postings and candidates that move through applied, screening, interview, offer, hired (no skipped stages; rejection allowed at any open stage).
- Monthly payroll: base salary minus the daily rate for approved unpaid leave days.
- Audit log of every change. Admin actions need an admin token.

## Not included in this version
ASP.NET Core, Angular, SQL Server, Hangfire, contracts, discipline, performance reports, policies, complaints and events are not part of this version.

## Run
```
docker compose up -d --build db
# Once the local database is ready, explicitly create its schema:
docker compose run --rm web python -m app.init_db
docker compose up --build web   # http://localhost:8000
```
Env: `DATABASE_URL` (PostgreSQL, SQLite if unset), `ADMIN_TOKEN`. Use a unique token outside local development. Keep it out of source, logs, and URLs.

Normal application startup neither initializes the schema nor adds sample records. Set up a fresh database separately in an approved maintenance step. `/health` checks database schema access without returning employee counts or records. An uninitialized database returns HTTP 503.

For optional local SQLite samples only, run this separately from startup in the `backend` directory:

```sh
DATABASE_URL=sqlite:///./hr-local.db python seed.py
```

The employee, leave, attendance, payroll, and audit reads require `X-Admin-Token`. The dashboard loads those records only after the operator unlocks it with the token. Leave requests and attendance writes also require the token. The public job list still shows job postings, but candidate details are returned only to authorized operators. Public applications still use the same endpoint.

## API
`GET /health`, `GET/POST /api/employees`, `GET/POST /api/leaves`, `POST /api/leaves/{id}/approve|reject`, `POST /api/attendance/{id}/in|out`, `GET/POST /api/jobs`, `POST /api/candidates`, `POST /api/candidates/{id}/stage`, `GET /api/payroll/{year}/{month}`, `GET /api/audit`.

Details in [TECHSTACK.md](./TECHSTACK.md).

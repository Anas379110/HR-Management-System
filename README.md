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
docker compose up --build   # http://localhost:8000
```
Env: `DATABASE_URL` (PostgreSQL, SQLite if unset), `ADMIN_TOKEN`. Sample records load on first start.

## API
`GET /health`, `GET/POST /api/employees`, `GET/POST /api/leaves`, `POST /api/leaves/{id}/approve|reject`, `POST /api/attendance/{id}/in|out`, `GET/POST /api/jobs`, `POST /api/candidates`, `POST /api/candidates/{id}/stage`, `GET /api/payroll/{year}/{month}`, `GET /api/audit`.

Details in [TECHSTACK.md](./TECHSTACK.md).

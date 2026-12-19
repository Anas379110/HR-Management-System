import calendar
import os
from hmac import compare_digest
from datetime import date, datetime
from typing import Literal
from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from .db import Session
from .models import Employee, Leave, Attendance, Job, Candidate, AuditLog

app = FastAPI(title="Integrated HR Management System")
STATIC = os.path.join(os.path.dirname(__file__), "static")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
STAGES = ["applied", "screening", "interview", "offer", "hired", "rejected"]


def db():
    s = Session()
    try:
        yield s
    finally:
        s.close()


def admin_token_valid(token: str) -> bool:
    return bool(ADMIN_TOKEN) and compare_digest(token.encode("utf-8"), ADMIN_TOKEN.encode("utf-8"))


def need_admin(x_admin_token: str = Header(default="")):
    if not admin_token_valid(x_admin_token):
        raise HTTPException(401, "admin token required")


@app.middleware("http")
async def prevent_api_caching(request, call_next):
    response = await call_next(request)
    if request.url.path == "/health" or request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def audit(s, action, detail):
    s.add(AuditLog(action=action, detail=detail))


def used_annual(s, emp_id):
    ls = s.scalars(select(Leave).where(Leave.employee_id == emp_id, Leave.kind == "annual", Leave.status == "approved")).all()
    return sum(l.days for l in ls)


def emp_out(s, e):
    used = used_annual(s, e.id)
    return {"id": e.id, "name": e.name, "department": e.department, "title": e.title, "salary": e.salary,
            "annual_leave_days": e.annual_leave_days, "annual_used": used, "annual_left": e.annual_leave_days - used}


class EmployeeIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    department: str = ""
    title: str = ""
    salary: float = Field(ge=0)


class LeaveIn(BaseModel):
    employee_id: int
    kind: Literal["annual", "unpaid", "sick"]
    start: date
    end: date


class JobIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    department: str = ""


class CandidateIn(BaseModel):
    job_id: int
    name: str = Field(min_length=1, max_length=120)


class StageIn(BaseModel):
    stage: Literal["applied", "screening", "interview", "offer", "hired", "rejected"]


@app.get("/health")
def health(s=Depends(db)):
    try:
        s.execute(select(Employee.id).limit(0))
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}


@app.get("/api/employees", dependencies=[Depends(need_admin)])
def employees(s=Depends(db)):
    return [emp_out(s, e) for e in s.scalars(select(Employee).order_by(Employee.id))]


@app.post("/api/employees", dependencies=[Depends(need_admin)])
def add_employee(b: EmployeeIn, s=Depends(db)):
    e = Employee(name=b.name, department=b.department, title=b.title, salary=b.salary)
    s.add(e)
    audit(s, "employee.create", b.name)
    s.commit()
    return emp_out(s, e)


@app.get("/api/leaves", dependencies=[Depends(need_admin)])
def leaves(s=Depends(db)):
    return [{"id": l.id, "employee": l.employee.name, "kind": l.kind, "start": str(l.start), "end": str(l.end),
             "days": l.days, "status": l.status} for l in s.scalars(select(Leave).order_by(Leave.id.desc()))]


@app.post("/api/leaves", dependencies=[Depends(need_admin)])
def request_leave(b: LeaveIn, s=Depends(db)):
    e = s.get(Employee, b.employee_id)
    if not e:
        raise HTTPException(404, "employee not found")
    if b.end < b.start:
        raise HTTPException(422, "end before start")
    days = (b.end - b.start).days + 1
    clash = s.scalars(select(Leave).where(Leave.employee_id == e.id, Leave.status != "rejected",
                                          Leave.start <= b.end, Leave.end >= b.start)).first()
    if clash:
        raise HTTPException(409, "overlaps an existing leave request")
    l = Leave(employee_id=e.id, kind=b.kind, start=b.start, end=b.end, days=days)
    s.add(l)
    audit(s, "leave.request", f"{e.name} {b.kind} {b.start}..{b.end} ({days}d)")
    s.commit()
    return {"id": l.id, "days": days, "status": l.status}


@app.post("/api/leaves/{lid}/{action}", dependencies=[Depends(need_admin)])
def decide(lid: int, action: Literal["approve", "reject"], s=Depends(db)):
    l = s.get(Leave, lid)
    if not l:
        raise HTTPException(404, "leave not found")
    if l.status != "pending":
        raise HTTPException(409, f"already {l.status}")
    if action == "approve" and l.kind == "annual":
        left = l.employee.annual_leave_days - used_annual(s, l.employee_id)
        if l.days > left:
            raise HTTPException(409, f"insufficient annual balance ({left} days left)")
    l.status = "approved" if action == "approve" else "rejected"
    audit(s, f"leave.{action}", f"#{l.id} {l.employee.name}")
    s.commit()
    return {"id": l.id, "status": l.status}


@app.post("/api/attendance/{emp_id}/{action}", dependencies=[Depends(need_admin)])
def punch(emp_id: int, action: Literal["in", "out"], s=Depends(db)):
    e = s.get(Employee, emp_id)
    if not e:
        raise HTTPException(404, "employee not found")
    today = date.today()
    rec = s.scalars(select(Attendance).where(Attendance.employee_id == emp_id, Attendance.day == today)).first()
    now = datetime.utcnow()
    if action == "in":
        if rec:
            raise HTTPException(409, "already checked in today")
        s.add(Attendance(employee_id=emp_id, day=today, check_in=now))
    else:
        if not rec:
            raise HTTPException(409, "not checked in today")
        if rec.check_out:
            raise HTTPException(409, "already checked out today")
        rec.check_out = now
    audit(s, f"attendance.{action}", e.name)
    s.commit()
    return {"employee": e.name, "action": action, "at": now.isoformat()}


@app.get("/api/attendance", dependencies=[Depends(need_admin)])
def attendance(s=Depends(db)):
    return [{"employee": s.get(Employee, a.employee_id).name, "day": str(a.day), "check_in": a.check_in.isoformat(),
             "check_out": a.check_out.isoformat() if a.check_out else None}
            for a in s.scalars(select(Attendance).order_by(Attendance.id.desc()).limit(50))]


@app.get("/api/jobs")
def jobs(x_admin_token: str = Header(default=""), s=Depends(db)):
    include_candidates = admin_token_valid(x_admin_token)
    out = []
    for j in s.scalars(select(Job).order_by(Job.id)):
        cs = s.scalars(select(Candidate).where(Candidate.job_id == j.id)).all() if include_candidates else []
        out.append({"id": j.id, "title": j.title, "department": j.department, "status": j.status,
                    "candidates": [{"id": c.id, "name": c.name, "stage": c.stage} for c in cs]})
    return out


@app.post("/api/jobs", dependencies=[Depends(need_admin)])
def add_job(b: JobIn, s=Depends(db)):
    j = Job(title=b.title, department=b.department)
    s.add(j)
    audit(s, "job.create", b.title)
    s.commit()
    return {"id": j.id}


@app.post("/api/candidates")
def apply(b: CandidateIn, s=Depends(db)):
    j = s.get(Job, b.job_id)
    if not j or j.status != "open":
        raise HTTPException(404, "open job not found")
    c = Candidate(job_id=j.id, name=b.name)
    s.add(c)
    audit(s, "candidate.apply", f"{b.name} -> {j.title}")
    s.commit()
    return {"id": c.id, "stage": c.stage}


@app.post("/api/candidates/{cid}/stage", dependencies=[Depends(need_admin)])
def move(cid: int, b: StageIn, s=Depends(db)):
    c = s.get(Candidate, cid)
    if not c:
        raise HTTPException(404, "candidate not found")
    if c.stage in ("hired", "rejected"):
        raise HTTPException(409, f"already {c.stage}")
    if b.stage != "rejected" and STAGES.index(b.stage) != STAGES.index(c.stage) + 1:
        raise HTTPException(409, f"next stage after {c.stage} is {STAGES[STAGES.index(c.stage) + 1]}")
    old = c.stage
    c.stage = b.stage
    audit(s, "candidate.stage", f"{c.name}: {old} -> {b.stage}")
    s.commit()
    return {"id": c.id, "stage": c.stage}


@app.get("/api/payroll/{year}/{month}", dependencies=[Depends(need_admin)])
def payroll(year: int, month: int, s=Depends(db)):
    if not 1 <= month <= 12:
        raise HTTPException(422, "bad month")
    first, dim = date(year, month, 1), calendar.monthrange(year, month)[1]
    last = date(year, month, dim)
    rows = []
    for e in s.scalars(select(Employee).order_by(Employee.id)):
        unpaid = 0
        for l in s.scalars(select(Leave).where(Leave.employee_id == e.id, Leave.kind == "unpaid", Leave.status == "approved")):
            a, b = max(l.start, first), min(l.end, last)
            if a <= b:
                unpaid += (b - a).days + 1
        ded = round(e.salary / dim * unpaid, 2)
        rows.append({"employee": e.name, "base": e.salary, "unpaid_days": unpaid, "deduction": ded, "net": round(e.salary - ded, 2)})
    return {"period": f"{year}-{month:02d}", "days_in_month": dim, "rows": rows}


@app.get("/api/audit", dependencies=[Depends(need_admin)])
def audit_log(s=Depends(db)):
    return [{"at": a.at.isoformat(), "action": a.action, "detail": a.detail}
            for a in s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(100))]


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC), name="static")

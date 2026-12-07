"""Load a few sample records on first start."""
from datetime import date
from app.main import Session, Base, engine, Employee, Leave, Job, Candidate, AuditLog, select

Base.metadata.create_all(engine)
s = Session()
if not s.scalars(select(Employee)).first():
    for n, d, t, sal in [("Sara Haddad", "Engineering", "Backend Developer", 3200), ("Omar Khalil", "Finance", "Accountant", 2800),
                         ("Lina Aziz", "HR", "HR Specialist", 2600)]:
        s.add(Employee(name=n, department=d, title=t, salary=sal))
        s.add(AuditLog(action="employee.create", detail=n))
    s.flush()
    s.add(Leave(employee_id=1, kind="annual", start=date(2026, 11, 2), end=date(2026, 11, 6), days=5, status="approved"))
    j = Job(title="QA Engineer", department="Engineering")
    s.add(j)
    s.flush()
    s.add(Candidate(job_id=j.id, name="Yusuf Demir"))
    s.commit()
s.close()

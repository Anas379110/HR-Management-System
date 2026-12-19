"""Load optional example records into a local SQLite database."""
from datetime import date
from app.db import Session, Base, engine
from app.models import Employee, Leave, Job, Candidate, AuditLog
from sqlalchemy import select


def load_samples():
    if engine.dialect.name != "sqlite":
        raise SystemExit("Sample data can only be loaded into local SQLite.")
    Base.metadata.create_all(engine)
    with Session() as s:
        if not s.scalars(select(Employee)).first():
            employees = []
            for n, d, t, sal in [("Sara Haddad", "Engineering", "Backend Developer", 3200), ("Omar Khalil", "Finance", "Accountant", 2800),
                                 ("Lina Aziz", "HR", "HR Specialist", 2600)]:
                employee = Employee(name=n, department=d, title=t, salary=sal)
                employees.append(employee)
                s.add(employee)
                s.add(AuditLog(action="employee.create", detail=n))
            s.flush()
            s.add(Leave(employee_id=employees[0].id, kind="annual", start=date(2026, 11, 2), end=date(2026, 11, 6), days=5, status="approved"))
            j = Job(title="QA Engineer", department="Engineering")
            s.add(j)
            s.flush()
            s.add(Candidate(job_id=j.id, name="Yusuf Demir"))
            s.commit()


if __name__ == "__main__":
    load_samples()

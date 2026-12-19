import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

# Create a database exclusively for this test process; never inherit a deployment URL.
fixture_dir = TemporaryDirectory()
fixture_db = Path(fixture_dir.name) / "fixture.db"
os.environ["DATABASE_URL"] = f"sqlite:///{fixture_db}"
os.environ["ADMIN_TOKEN"] = "only-for-local-integration-tests"

from app import main
from app.init_db import initialize
from seed import load_samples


class AuthorizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initialize()
        load_samples()
        cls.client = TestClient(main.app)
        cls.auth = {"X-Admin-Token": os.environ["ADMIN_TOKEN"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_protected_reads_require_current_token_and_prevent_storage(self):
        routes = ("/api/employees", "/api/leaves", "/api/attendance", "/api/payroll/2026/12", "/api/audit")
        for route in routes:
            with self.subTest(route=route):
                for headers in ({}, {"X-Admin-Token": "not-the-fixture-token"}):
                    response = self.client.get(route, headers=headers)
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.json(), {"detail": "admin token required"})
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                valid = self.client.get(route, headers=self.auth)
                self.assertEqual(valid.status_code, 200)
                self.assertEqual(valid.headers["Cache-Control"], "no-store")
        self.assertIn("salary", self.client.get("/api/employees", headers=self.auth).json()[0])

    def test_auth_is_fail_closed_if_unconfigured(self):
        with patch.object(main, "ADMIN_TOKEN", ""):
            self.assertEqual(self.client.get("/api/employees", headers=self.auth).status_code, 401)
            self.assertEqual(self.client.get("/api/jobs", headers=self.auth).json()[0]["candidates"], [])

    def test_employee_related_writes_need_authorized_operator(self):
        self.assertEqual(self.client.post("/api/leaves", json={}).status_code, 401)
        self.assertEqual(self.client.post("/api/attendance/2/in").status_code, 401)
        self.assertEqual(self.client.post("/api/leaves", json={}, headers=self.auth).status_code, 422)
        self.assertEqual(self.client.post("/api/attendance/2/in", headers=self.auth).status_code, 200)
        self.assertTrue(self.client.get("/api/attendance", headers=self.auth).json())

    def test_public_job_list_and_application_still_work_without_candidate_disclosure(self):
        public = self.client.get("/api/jobs").json()
        self.assertEqual(public[0]["title"], "QA Engineer")
        self.assertEqual(public[0]["candidates"], [])
        self.assertEqual(self.client.get("/api/jobs", headers={"X-Admin-Token":"wrong"}).json()[0]["candidates"], [])
        application = self.client.post("/api/candidates", json={"job_id":public[0]["id"], "name":"Local fixture candidate"})
        self.assertEqual(application.status_code, 200)
        self.assertEqual(self.client.get("/api/jobs").json()[0]["candidates"], [])
        admin = self.client.get("/api/jobs", headers=self.auth).json()
        self.assertIn("Local fixture candidate", [row["name"] for row in admin[0]["candidates"]])

    def test_health_reports_readiness_without_personnel_meta(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status":"ok"})
        self.assertEqual(response.headers["Cache-Control"], "no-store")


class StartupTests(unittest.TestCase):
    def test_import_never_creates_schema_and_health_handles_uninitialized_db(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "uninitialized.db"
            env = {**os.environ, "DATABASE_URL":f"sqlite:///{path}"}
            script = '''from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from app.main import app
from app.db import engine
assert not Path(engine.url.database).exists()
with TestClient(app) as client:
    r=client.get('/health')
    assert (r.status_code,r.json())==(503,{'status':'unavailable'})
assert inspect(engine).get_table_names()==[]
'''
            subprocess.run([sys.executable,"-c",script],env=env,check=True)

    def test_sample_loader_refuses_non_sqlite_without_connecting(self):
        env = {**os.environ, "DATABASE_URL":"postgresql://ignored:ignored@localhost:1/unused"}
        cmd = subprocess.run([sys.executable,"seed.py"],env=env,capture_output=True,text=True,timeout=8)
        self.assertNotEqual(cmd.returncode,0)
        self.assertIn("Sample data can only be loaded into local SQLite.",cmd.stderr)

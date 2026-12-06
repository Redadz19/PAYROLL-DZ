"""Integration smoke test for authentication, authorization and tenant isolation."""
from fastapi.testclient import TestClient
from pathlib import Path
from datetime import date, timedelta
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import hash_password
from app.db import models  # noqa: F401
from app.db.models import Organization, Permission, Role, RolePermission, User, UserRole
from app.db.session import Base, SessionLocal, engine
from app.main import app

try:
    Settings(app_env="production", secret_key="change-this-placeholder-secret-that-is-long-enough")
    raise AssertionError("Production accepted an example secret")
except ValidationError:
    pass
Settings(app_env="production", secret_key="valid-production-secret-value-1234567890")

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

with SessionLocal() as db:
    org_a = Organization(legal_name="Test Organization A")
    org_b = Organization(legal_name="Test Organization B")
    db.add_all([org_a, org_b])
    db.flush()
    permission = Permission(code="hr:read", description="Read HR data")
    role = Role(code="test_reader", name_ar="قارئ تجريبي", is_system=True)
    db.add_all([permission, role])
    db.flush()
    db.add(RolePermission(role_id=role.id, permission_id=permission.id))
    admin = User(username="testadmin", password_hash=hash_password("Admin-Test-Password-2026!"), is_superuser=True, is_active=True)
    reader = User(username="testreader", password_hash=hash_password("Reader-Test-Password-2026!"), organization_id=org_a.id, is_active=True)
    db.add_all([admin, reader])
    db.flush()
    db.add(UserRole(user_id=reader.id, role_id=role.id))
    db.commit()
    org_a_id = org_a.id
    org_b_id = org_b.id

with TestClient(app) as client:
    assert client.get("/api/v1/hr/organizations").status_code == 401
    login = client.post("/api/v1/auth/token", data={"username": "testadmin", "password": "Admin-Test-Password-2026!"})
    assert login.status_code == 200, login.text
    admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/hr/organizations", headers=admin_headers).status_code == 200
    employee_a = client.post("/api/v1/hr/employees", headers=admin_headers, json={
        "organization_id": org_a_id, "employee_code": "QA-001",
        "first_name_ar": "اختبار", "last_name_ar": "أول"
    })
    assert employee_a.status_code == 201, employee_a.text
    employee_b = client.post("/api/v1/hr/employees", headers=admin_headers, json={
        "organization_id": org_b_id, "employee_code": "QB-001",
        "first_name_ar": "اختبار", "last_name_ar": "ثان"
    })
    assert employee_b.status_code == 201, employee_b.text
    employee_a_id = employee_a.json()["id"]
    employee_b_id = employee_b.json()["id"]
    assignment = client.post(
        f"/api/v1/hr/employees/{employee_a_id}/assignments",
        headers=admin_headers,
        json={"effective_from": "2024-01-01", "effective_to": "2024-12-31", "reason": "Initial assignment"},
    )
    assert assignment.status_code == 201, assignment.text
    assignment_id = assignment.json()["id"]
    overlap = client.post(
        f"/api/v1/hr/employees/{employee_a_id}/assignments",
        headers=admin_headers,
        json={"effective_from": "2024-06-01"},
    )
    assert overlap.status_code == 409, overlap.text
    next_assignment = client.post(
        f"/api/v1/hr/employees/{employee_a_id}/assignments",
        headers=admin_headers,
        json={"effective_from": "2025-01-01", "reason": "Promotion"},
    )
    assert next_assignment.status_code == 201, next_assignment.text
    assert next_assignment.json()["id"] != assignment_id
    history = client.get(
        f"/api/v1/hr/employees/{employee_a_id}/assignments",
        headers=admin_headers,
    )
    assert history.status_code == 200 and len(history.json()) == 2, history.text
    assert history.json()[1]["effective_to"] == "2024-12-31", history.text
    changed = client.patch(f"/api/v1/hr/employees/{employee_a_id}", headers=admin_headers, json={"phone": "0550000000"})
    assert changed.status_code == 200, changed.text

    for employee_id, contract_ref, end_offset in (
        (employee_a_id, "QA-CONTRACT", 10),
        (employee_b_id, "QB-CONTRACT", 12),
    ):
        contract = client.post(
            f"/api/v1/hr/employees/{employee_id}/contracts",
            headers=admin_headers,
            json={
                "employee_id": employee_id,
                "contract_reference": contract_ref,
                "contract_type": "محدد المدة",
                "start_date": date.today().isoformat(),
                "end_date": (date.today() + timedelta(days=end_offset)).isoformat(),
            },
        )
        assert contract.status_code == 201, contract.text

    reader_login = client.post("/api/v1/auth/token", data={"username": "testreader", "password": "Reader-Test-Password-2026!"})
    assert reader_login.status_code == 200, reader_login.text
    reader_headers = {"Authorization": f"Bearer {reader_login.json()['access_token']}"}
    alerts = client.get("/api/v1/hr/alerts/expiring?days=30", headers=reader_headers)
    assert alerts.status_code == 200, alerts.text
    assert alerts.json()["total"] == 1, alerts.text
    assert alerts.json()["items"][0]["organization_id"] == org_a_id, alerts.text
    assert alerts.json()["items"][0]["category"] == "QA-CONTRACT", alerts.text
    own_contracts = client.get(f"/api/v1/hr/employees/{employee_a_id}/contracts", headers=reader_headers)
    assert own_contracts.status_code == 200 and len(own_contracts.json()) == 1, own_contracts.text
    foreign_contracts = client.get(f"/api/v1/hr/employees/{employee_b_id}/contracts", headers=reader_headers)
    assert foreign_contracts.status_code == 403, foreign_contracts.text
    assert client.get("/api/v1/hr/organizations", headers=reader_headers).status_code == 200
    assert client.get(f"/api/v1/hr/employees?organization_id={org_a_id}", headers=reader_headers).status_code == 200
    assert client.get(f"/api/v1/hr/employees/{employee_b_id}", headers=reader_headers).status_code == 403
    assert client.patch(f"/api/v1/hr/employees/{employee_a_id}", headers=reader_headers, json={"phone": "0551111111"}).status_code == 403
    assert client.get(f"/api/v1/hr/employees/{employee_a_id}/assignments", headers=reader_headers).status_code == 200
    assert client.get(f"/api/v1/hr/employees/{employee_b_id}/assignments", headers=reader_headers).status_code == 403
    assert client.post(
        f"/api/v1/hr/employees/{employee_a_id}/assignments",
        headers=reader_headers,
        json={"effective_from": "2025-01-01"},
    ).status_code == 403
    assert client.get(f"/api/v1/hr/departments?organization_id={org_b_id}", headers=reader_headers).status_code == 403
    assert client.post("/api/v1/hr/organizations", json={"legal_name": "Unauthorized Org"}, headers=reader_headers).status_code == 403

    bad_login = client.post("/api/v1/auth/token", data={"username": "testadmin", "password": "wrong-password"})
    assert bad_login.status_code == 401

print("Authentication, permission enforcement and organization isolation checks passed.")

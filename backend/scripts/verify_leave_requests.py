"""Integration checks for leave request validation, decisions and tenant isolation."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db import models  # noqa: F401
from app.db.models import (
    Employee, Organization, Permission, Role, RolePermission, User, UserRole,
)
from app.db.session import Base, SessionLocal, engine
from app.main import app

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

with SessionLocal() as db:
    org_a = Organization(legal_name="Leave Test Organization A")
    org_b = Organization(legal_name="Leave Test Organization B")
    db.add_all([org_a, org_b])
    db.flush()
    employee_a = Employee(
        organization_id=org_a.id, employee_code="LV-A-001",
        first_name_ar="أحمد", last_name_ar="اختبار",
    )
    employee_b = Employee(
        organization_id=org_b.id, employee_code="LV-B-001",
        first_name_ar="سليم", last_name_ar="اختبار",
    )
    admin = User(
        username="leave_admin", password_hash=hash_password("Leave-Admin-Password!"),
        is_superuser=True, is_active=True,
    )
    reader = User(
        username="leave_reader", password_hash=hash_password("Leave-Reader-Password!"),
        organization_id=org_a.id, is_active=True,
    )
    read_perm = Permission(code="hr:read", description="Read HR")
    write_perm = Permission(code="hr:write", description="Write HR")
    role = Role(code="leave_test_role", name_ar="إدارة الرخص")
    db.add_all([employee_a, employee_b, admin, reader, read_perm, write_perm, role])
    db.flush()
    db.add_all([
        RolePermission(role_id=role.id, permission_id=read_perm.id),
        RolePermission(role_id=role.id, permission_id=write_perm.id),
        UserRole(user_id=reader.id, role_id=role.id),
    ])
    employee_a_id, employee_b_id = employee_a.id, employee_b.id
    org_a_id, org_b_id = org_a.id, org_b.id
    db.commit()

with TestClient(app) as client:
    def login(username, password):
        response = client.post(
            "/api/v1/auth/token",
            data={"username": username, "password": password},
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    admin_headers = login("leave_admin", "Leave-Admin-Password!")
    reader_headers = login("leave_reader", "Leave-Reader-Password!")

    def create(employee_id, start, end, leave_type="annual", days=2):
        return client.post("/api/v1/leave-requests", headers=admin_headers, json={
            "employee_id": employee_id, "leave_type": leave_type,
            "start_date": start, "end_date": end, "requested_days": days,
            "is_paid": True, "reason": "طلب رخصة لأغراض الاختبار",
        })

    invalid = create(employee_a_id, "2026-08-10", "2026-08-09")
    assert invalid.status_code == 422, invalid.text

    created = create(employee_a_id, "2026-08-10", "2026-08-11")
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]
    assert created.json()["status"] == "pending"

    # Pending requests reserve their date range and cannot be duplicated.
    assert create(employee_a_id, "2026-08-11", "2026-08-12").status_code == 409

    scoped = client.get("/api/v1/leave-requests", headers=reader_headers, params={
        "organization_id": org_a_id,
    })
    assert scoped.status_code == 200 and len(scoped.json()) == 1, scoped.text
    forbidden = client.get("/api/v1/leave-requests", headers=reader_headers, params={
        "organization_id": org_b_id,
    })
    assert forbidden.status_code == 403, forbidden.text
    cross_org_create = create(employee_b_id, "2026-08-20", "2026-08-21")
    assert cross_org_create.status_code == 201
    hidden = client.get("/api/v1/leave-requests", headers=reader_headers, params={
        "organization_id": org_a_id, "employee_id": employee_b_id,
    })
    assert hidden.status_code == 200 and hidden.json() == [], hidden.text

    approved = client.post(
        f"/api/v1/leave-requests/{request_id}/approve",
        headers=admin_headers, json={"decision_note": "اعتماد اختباري"},
    )
    assert approved.status_code == 200 and approved.json()["status"] == "approved", approved.text
    assert client.post(
        f"/api/v1/leave-requests/{request_id}/reject",
        headers=admin_headers, json={"decision_note": "قرار متعارض"},
    ).status_code == 409
    assert create(employee_a_id, "2026-08-11", "2026-08-12").status_code == 409

    rejected_candidate = create(employee_a_id, "2026-09-01", "2026-09-02", "sick")
    assert rejected_candidate.status_code == 201, rejected_candidate.text
    rejected = client.post(
        f"/api/v1/leave-requests/{rejected_candidate.json()['id']}/reject",
        headers=admin_headers, json={"decision_note": "مرفقات غير مكتملة"},
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected", rejected.text

print("Leave request validation, overlap protection, decisions and tenant isolation passed.")

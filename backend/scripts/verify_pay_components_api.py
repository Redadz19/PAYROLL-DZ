"""Integration checks for pay component definitions and employee assignments."""
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db import models  # noqa: F401
from app.db.models import Employee, Organization, Permission, Role, RolePermission, User, UserRole
from app.db.session import Base, SessionLocal, engine
from app.main import app

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

with SessionLocal() as db:
    org = Organization(legal_name="Pay Component API Test")
    other_org = Organization(legal_name="Other Tenant Test")
    db.add_all([org, other_org])
    db.flush()
    employee = Employee(
        organization_id=org.id,
        employee_code="TEST-001",
        first_name_ar="موظف",
        last_name_ar="اختبار",
        employment_status="active",
    )
    db.add(employee)
    read_permission = Permission(code="hr:read", description="Read HR and payroll")
    write_permission = Permission(code="hr:write", description="Write HR and payroll")
    role = Role(code="pay_component_test_role", name_ar="اختبار عناصر الأجر", is_system=True)
    db.add_all([read_permission, write_permission, role])
    db.flush()
    db.add_all([
        RolePermission(role_id=role.id, permission_id=read_permission.id),
        RolePermission(role_id=role.id, permission_id=write_permission.id),
    ])
    admin = User(
        username="component_admin",
        password_hash=hash_password("Component-Admin-Test-Password!"),
        is_superuser=True,
        is_active=True,
    )
    reader = User(
        username="component_reader",
        password_hash=hash_password("Component-Reader-Test-Password!"),
        organization_id=org.id,
        is_active=True,
    )
    db.add_all([admin, reader])
    db.flush()
    db.add(UserRole(user_id=reader.id, role_id=role.id))
    org_id, other_org_id, employee_id = org.id, other_org.id, employee.id
    db.commit()

with TestClient(app) as client:
    def token(username, password):
        response = client.post(
            "/api/v1/auth/token",
            data={"username": username, "password": password},
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    admin_headers = token("component_admin", "Component-Admin-Test-Password!")
    reader_headers = token("component_reader", "Component-Reader-Test-Password!")

    payload = {
        "organization_id": org_id,
        "code": "BASE",
        "name_ar": "الأجر الأساسي",
        "name_fr": "Salaire de base",
        "kind": "earning",
        "taxable_for_irg": True,
        "subject_to_social_security": True,
    }
    created = client.post("/api/v1/payroll/components", json=payload, headers=admin_headers)
    assert created.status_code == 201, created.text
    component_id = created.json()["id"]

    assert client.get(
        f"/api/v1/payroll/components?organization_id={other_org_id}",
        headers=reader_headers,
    ).status_code == 403
    assert len(client.get(
        f"/api/v1/payroll/components?organization_id={org_id}",
        headers=reader_headers,
    ).json()) == 1

    invalid = {**payload, "code": "BAD", "kind": "employee_deduction", "taxable_for_irg": True}
    assert client.post(
        "/api/v1/payroll/components", json=invalid, headers=admin_headers
    ).status_code == 422

    assignment_payload = {
        "pay_component_id": component_id,
        "amount": "42000.00",
        "effective_from": "2026-01-01",
        "effective_to": "2026-12-31",
        "notes": "قيمة اختبارية فقط",
    }
    assigned = client.post(
        f"/api/v1/payroll/employees/{employee_id}/components",
        json=assignment_payload,
        headers=admin_headers,
    )
    assert assigned.status_code == 201, assigned.text

    overlap = {
        **assignment_payload,
        "effective_from": "2026-06-01",
        "effective_to": "2027-03-31",
    }
    assert client.post(
        f"/api/v1/payroll/employees/{employee_id}/components",
        json=overlap,
        headers=admin_headers,
    ).status_code == 409

    active = client.get(
        f"/api/v1/payroll/employees/{employee_id}/components?on_date=2026-07-01",
        headers=reader_headers,
    )
    assert active.status_code == 200, active.text
    assert len(active.json()) == 1
    expired = client.get(
        f"/api/v1/payroll/employees/{employee_id}/components?on_date=2027-01-01",
        headers=reader_headers,
    )
    assert expired.status_code == 200 and expired.json() == []

    rule_payload = {
        "code": "PREVIEW-TEST-ONLY",
        "version": "1.0",
        "name_ar": "قواعد اصطناعية لا تستخدم فعلياً",
        "effective_from": "2026-01-01",
        "effective_to": "2026-12-31",
        "calculation_config": {
            "employee_social_rate": "9",
            "employer_social_rate": "25",
            "social_security_ceiling": "30000",
            "tax_brackets": [
                {"lower": "0", "upper": "10000", "rate_percent": "0"},
                {"lower": "10000", "upper": None, "rate_percent": "10"},
            ],
        },
        "legal_sources": [{
            "title": "مرجع اصطناعي للاختبار",
            "issuing_authority": "جهة اختبارية",
            "legal_reference": "TEST ONLY",
            "publication_date": "2025-12-01",
            "effective_date": "2026-01-01",
        }],
    }
    draft = client.post("/api/v1/payroll/rules", json=rule_payload, headers=admin_headers)
    assert draft.status_code == 201, draft.text
    rule_id = draft.json()["id"]
    validated = client.post(
        f"/api/v1/payroll/rules/{rule_id}/validate",
        json={"verification_note": "اعتماد اصطناعي للاختبار الآلي فقط، ولا يمثل اعتماداً قانونياً."},
        headers=admin_headers,
    )
    assert validated.status_code == 200, validated.text

    preview = client.get(
        f"/api/v1/payroll/employees/{employee_id}/preview",
        params={
            "rule_set_id": rule_id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
        },
        headers=reader_headers,
    )
    assert preview.status_code == 200, preview.text
    preview_data = preview.json()
    assert preview_data["gross_earnings"] == "42000.00"
    assert preview_data["social_security_base"] == "30000.00"
    assert preview_data["employee_social_contribution"] == "2700.00"
    assert preview_data["employer_social_contribution"] == "7500.00"
    assert preview_data["net_payable"] == "36370.00"
    assert preview_data["rules_version"] == "1.0"

    closed = client.patch(
        f"/api/v1/payroll/employees/{employee_id}/components/{assigned.json()['id']}/close",
        json={"effective_to": "2026-07-31"},
        headers=admin_headers,
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["effective_to"] == "2026-07-31"
    assert client.get(
        f"/api/v1/payroll/employees/{employee_id}/components?on_date=2026-07-31",
        headers=reader_headers,
    ).json()
    assert client.get(
        f"/api/v1/payroll/employees/{employee_id}/components?on_date=2026-08-01",
        headers=reader_headers,
    ).json() == []

    partial_assignment = {
        "pay_component_id": component_id,
        "amount": "5000.00",
        "effective_from": "2026-07-01",
        "effective_to": "2026-08-15",
    }
    # The overlapping assignment is correctly rejected before it can alter the preview.
    assert client.post(
        f"/api/v1/payroll/employees/{employee_id}/components",
        json=partial_assignment,
        headers=admin_headers,
    ).status_code == 409

    next_assignment = {
        **partial_assignment,
        "effective_from": "2026-08-01",
    }
    next_assigned = client.post(
        f"/api/v1/payroll/employees/{employee_id}/components",
        json=next_assignment,
        headers=admin_headers,
    )
    assert next_assigned.status_code == 201, next_assigned.text

    # Replacement is one atomic operation: the prior row is closed and the new row is created together.
    open_assignment = {
        "pay_component_id": component_id,
        "amount": "5200.00",
        "effective_from": "2026-08-16",
        "effective_to": None,
        "notes": "إسناد مستمر للاختبار",
    }
    opened = client.post(
        f"/api/v1/payroll/employees/{employee_id}/components",
        json=open_assignment,
        headers=admin_headers,
    )
    assert opened.status_code == 201, opened.text

    replacement = {
        **open_assignment,
        "amount": "5500.00",
        "effective_from": "2026-09-01",
    }
    replaced = client.post(
        f"/api/v1/payroll/employees/{employee_id}/components/replace",
        json=replacement,
        headers=admin_headers,
    )
    assert replaced.status_code == 201, replaced.text
    assert replaced.json()["amount"] == "5500.00"
    timeline = client.get(
        f"/api/v1/payroll/employees/{employee_id}/components",
        headers=reader_headers,
    )
    assert timeline.status_code == 200, timeline.text
    prior_row = next(item for item in timeline.json() if item["id"] == opened.json()["id"])
    assert prior_row["effective_to"] == "2026-08-31"
    current_row = next(item for item in timeline.json() if item["id"] == replaced.json()["id"])
    assert current_row["effective_from"] == "2026-09-01"
    assert current_row["effective_to"] is None

    # A backdated replacement must be rejected without changing the later open assignment.
    rejected_backdate = client.post(
        f"/api/v1/payroll/employees/{employee_id}/components/replace",
        json={**replacement, "amount": "6000.00", "effective_from": "2026-08-20"},
        headers=admin_headers,
    )
    assert rejected_backdate.status_code == 409, rejected_backdate.text
    timeline_after_rejection = client.get(
        f"/api/v1/payroll/employees/{employee_id}/components",
        headers=reader_headers,
    ).json()
    still_open = next(item for item in timeline_after_rejection if item["id"] == replaced.json()["id"])
    assert still_open["effective_to"] is None

print("Pay component catalog, tenant isolation, effective dating and payroll preview checks passed.")

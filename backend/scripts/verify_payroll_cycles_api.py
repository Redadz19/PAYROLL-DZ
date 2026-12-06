"""Integration checks for monthly payroll runs, frozen payslips and closure."""
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db import models  # noqa: F401
from app.db.models import (
    Employee, EmployeePayComponent, Organization, PayComponent, PayrollRuleSetRecord,
    Permission, Role, RolePermission, User, UserRole,
)
from app.db.session import Base, SessionLocal, engine
from app.main import app

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

CONFIG = {
    "employee_social_rate": "9",
    "employer_social_rate": "25",
    "social_security_ceiling": "30000",
    "tax_brackets": [
        {"lower": "0", "upper": "10000", "rate_percent": "0"},
        {"lower": "10000", "upper": None, "rate_percent": "10"},
    ],
    "deduct_employee_social_from_tax_base": True,
    "taxable_base_deduction": "0",
    "tax_relief_percent": "0",
}

with SessionLocal() as db:
    org = Organization(legal_name="Payroll Cycle Test")
    other_org = Organization(legal_name="Payroll Cycle Other Tenant")
    db.add_all([org, other_org])
    db.flush()
    employee = Employee(
        organization_id=org.id, employee_code="CYCLE-001",
        first_name_ar="موظف", last_name_ar="دورة",
        hire_date=date(2025, 1, 1), employment_status="active",
    )
    component = PayComponent(
        organization_id=org.id, code="BASE", name_ar="الأجر الأساسي",
        kind="earning", taxable_for_irg=True, subject_to_social_security=True,
    )
    db.add_all([employee, component])
    db.flush()
    db.add(EmployeePayComponent(
        employee_id=employee.id, pay_component_id=component.id,
        amount="42000.00", effective_from=date(2026, 1, 1), effective_to=None,
    ))
    rules = PayrollRuleSetRecord(
        organization_id=org.id, code="CYCLE-TEST-ONLY", version="1.0",
        name_ar="قواعد اختبارية فقط", effective_from=date(2026, 1, 1),
        effective_to=date(2026, 12, 31), status="validated", currency="DZD",
        calculation_config=CONFIG,
        legal_sources=[{"title": "TEST ONLY", "issuing_authority": "TEST",
                        "legal_reference": "TEST", "effective_date": "2026-01-01"}],
        verification_note="اختبار آلي فقط، لا يمثل اعتماداً قانونياً.",
    )
    db.add(rules)
    read_permission = Permission(code="hr:read", description="Read payroll")
    write_permission = Permission(code="hr:write", description="Write payroll")
    role = Role(code="cycle_reader_role", name_ar="قارئ")
    db.add_all([read_permission, write_permission, role])
    db.flush()
    db.add_all([
        RolePermission(role_id=role.id, permission_id=read_permission.id),
        RolePermission(role_id=role.id, permission_id=write_permission.id),
    ])
    admin = User(
        username="cycle_admin", password_hash=hash_password("Cycle-Admin-Password!"),
        is_superuser=True, is_active=True,
    )
    reader = User(
        username="cycle_reader", password_hash=hash_password("Cycle-Reader-Password!"),
        organization_id=other_org.id, is_active=True,
    )
    db.add_all([admin, reader])
    db.flush()
    db.add(UserRole(user_id=reader.id, role_id=role.id))
    org_id, other_org_id, employee_id, rule_id = org.id, other_org.id, employee.id, rules.id
    db.commit()

with TestClient(app) as client:
    def login(username, password):
        response = client.post("/api/v1/auth/token", data={"username": username, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    admin_headers = login("cycle_admin", "Cycle-Admin-Password!")
    reader_headers = login("cycle_reader", "Cycle-Reader-Password!")

    created = client.post(
        "/api/v1/payroll/periods",
        json={"organization_id": org_id, "year": 2026, "month": 7},
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    period = created.json()
    assert period["period_start"] == "2026-07-01"
    assert period["period_end"] == "2026-07-31"
    period_id = period["id"]
    assert client.post(
        "/api/v1/payroll/periods",
        json={"organization_id": org_id, "year": 2026, "month": 7},
        headers=admin_headers,
    ).status_code == 409

    assert client.get(
        f"/api/v1/payroll/periods?organization_id={org_id}",
        headers=reader_headers,
    ).status_code == 403

    run_response = client.post(
        f"/api/v1/payroll/periods/{period_id}/runs",
        json={"rule_set_id": rule_id},
        headers=admin_headers,
    )
    assert run_response.status_code == 201, run_response.text
    run_id = run_response.json()["id"]
    assert run_response.json()["status"] == "draft"

    calculated = client.post(f"/api/v1/payroll/runs/{run_id}/calculate", headers=admin_headers)
    assert calculated.status_code == 200, calculated.text
    assert calculated.json()["status"] == "calculated"
    assert calculated.json()["totals_snapshot"]["gross_earnings"] == "42000.00"
    assert calculated.json()["totals_snapshot"]["net_payable"] == "36370.00"

    slips_response = client.get(f"/api/v1/payroll/runs/{run_id}/payslips", headers=admin_headers)
    assert slips_response.status_code == 200, slips_response.text
    slips = slips_response.json()
    assert len(slips) == 1
    slip = slips[0]
    assert slip["employee_name_snapshot"] == "موظف دورة"
    assert slip["rules_version_snapshot"] == "1.0"
    assert slip["calculation_snapshot"]["calculation_config"]["employee_social_rate"] == "9"
    assert len(slip["lines"]) == 1
    slip_id = slip["id"]

    # Snapshot data must remain stable if live HR/pay-component records change.
    with SessionLocal() as db:
        live_employee = db.get(Employee, employee_id)
        live_employee.first_name_ar = "اسم"
        live_component = db.query(PayComponent).filter_by(code="BASE", organization_id=org_id).one()
        live_component.name_ar = "تسمية معدلة"
        db.commit()
    frozen = client.get(f"/api/v1/payroll/payslips/{slip_id}", headers=admin_headers).json()
    assert frozen["employee_name_snapshot"] == "موظف دورة"
    assert frozen["lines"][0]["component_name_snapshot"] == "الأجر الأساسي"

    approved = client.post(f"/api/v1/payroll/runs/{run_id}/approve", headers=admin_headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    closed = client.post(f"/api/v1/payroll/runs/{run_id}/close", headers=admin_headers)
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"
    assert client.post(
        f"/api/v1/payroll/runs/{run_id}/calculate", headers=admin_headers
    ).status_code == 409
    assert client.post(
        f"/api/v1/payroll/periods/{period_id}/runs",
        json={"rule_set_id": rule_id},
        headers=admin_headers,
    ).status_code == 409

    # A failed multi-employee calculation must roll back every partially written payslip.
    with SessionLocal() as db:
        db.add(Employee(
            organization_id=org_id, employee_code="CYCLE-002",
            first_name_ar="موظف", last_name_ar="بلا عناصر",
            hire_date=date(2025, 1, 1), employment_status="active",
        ))
        db.commit()
    august = client.post(
        "/api/v1/payroll/periods",
        json={"organization_id": org_id, "year": 2026, "month": 8},
        headers=admin_headers,
    )
    assert august.status_code == 201, august.text
    august_run = client.post(
        f"/api/v1/payroll/periods/{august.json()['id']}/runs",
        json={"rule_set_id": rule_id}, headers=admin_headers,
    )
    assert august_run.status_code == 201, august_run.text
    august_run_id = august_run.json()["id"]
    failed_calculation = client.post(
        f"/api/v1/payroll/runs/{august_run_id}/calculate", headers=admin_headers
    )
    assert failed_calculation.status_code == 422, failed_calculation.text
    assert client.get(
        f"/api/v1/payroll/runs/{august_run_id}", headers=admin_headers
    ).json()["status"] == "draft"
    assert client.get(
        f"/api/v1/payroll/runs/{august_run_id}/payslips", headers=admin_headers
    ).json() == []

print("Monthly payroll periods, calculation snapshots, tenant isolation and closure checks passed.")

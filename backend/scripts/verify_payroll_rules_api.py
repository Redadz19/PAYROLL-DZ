"""API checks for versioned payroll rule-set drafts and validation."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db import models  # noqa: F401
from app.db.models import Organization, Permission, Role, RolePermission, User, UserRole
from app.db.session import Base, SessionLocal, engine
from app.main import app

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

with SessionLocal() as db:
    organization = Organization(legal_name="Payroll Rules API Test")
    db.add(organization)
    db.flush()
    reader_permission = Permission(code="hr:read", description="Read HR and payroll rules")
    reader_role = Role(code="payroll_rules_reader", name_ar="قارئ قواعد الأجور", is_system=True)
    db.add_all([reader_permission, reader_role])
    db.flush()
    db.add(RolePermission(role_id=reader_role.id, permission_id=reader_permission.id))
    admin = User(
        username="rules_admin",
        password_hash=hash_password("Rules-Admin-Test-Password!"),
        is_superuser=True,
        is_active=True,
    )
    reader = User(
        username="rules_reader",
        password_hash=hash_password("Rules-Reader-Test-Password!"),
        organization_id=organization.id,
        is_active=True,
    )
    db.add_all([admin, reader])
    db.flush()
    db.add(UserRole(user_id=reader.id, role_id=reader_role.id))
    db.commit()

config = {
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

with TestClient(app) as client:
    admin_login = client.post(
        "/api/v1/auth/token",
        data={"username": "rules_admin", "password": "Rules-Admin-Test-Password!"},
    )
    assert admin_login.status_code == 200, admin_login.text
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    reader_login = client.post(
        "/api/v1/auth/token",
        data={"username": "rules_reader", "password": "Rules-Reader-Test-Password!"},
    )
    assert reader_login.status_code == 200, reader_login.text
    reader_headers = {"Authorization": f"Bearer {reader_login.json()['access_token']}"}

    payload = {
        "code": "TEST-ONLY-2026",
        "version": "1.0",
        "name_ar": "قواعد اختبارية وليست قانونية",
        "effective_from": "2026-01-01",
        "effective_to": "2026-12-31",
        "calculation_config": config,
        "legal_sources": [{
            "title": "مصدر اصطناعي للاختبار",
            "issuing_authority": "جهة اختبارية",
            "legal_reference": "TEST ONLY",
            "publication_date": "2025-12-01",
            "effective_date": "2026-01-01",
            "url": None,
        }],
    }
    created = client.post("/api/v1/payroll/rules", json=payload, headers=admin_headers)
    assert created.status_code == 201, created.text
    rule_id = created.json()["id"]
    assert created.json()["status"] == "draft"

    assert client.get("/api/v1/payroll/rules", headers=admin_headers).json() == []
    assert len(client.get(
        "/api/v1/payroll/rules?include_drafts=true", headers=admin_headers
    ).json()) == 1
    assert client.get(
        f"/api/v1/payroll/rules/{rule_id}", headers=reader_headers
    ).status_code == 404
    assert client.post(
        f"/api/v1/payroll/rules/{rule_id}/validate",
        json={"verification_note": "اختبار صلاحية اعتماد غير مخول"},
        headers=reader_headers,
    ).status_code == 403

    validated = client.post(
        f"/api/v1/payroll/rules/{rule_id}/validate",
        json={"verification_note": "اعتماد اختباري فقط؛ المصدر والبيانات اصطناعية ولا تصلح للأجور الفعلية."},
        headers=admin_headers,
    )
    assert validated.status_code == 200, validated.text
    assert validated.json()["status"] == "validated"
    assert len(client.get("/api/v1/payroll/rules", headers=reader_headers).json()) == 1

    overlap_payload = {**payload, "version": "2.0", "effective_from": "2026-06-01"}
    overlap_create = client.post("/api/v1/payroll/rules", json=overlap_payload, headers=admin_headers)
    assert overlap_create.status_code == 201, overlap_create.text
    overlap_id = overlap_create.json()["id"]
    overlap_validate = client.post(
        f"/api/v1/payroll/rules/{overlap_id}/validate",
        json={"verification_note": "محاولة اعتماد إصدار متداخل للاختبار فقط."},
        headers=admin_headers,
    )
    assert overlap_validate.status_code == 409, overlap_validate.text

print("Payroll rule-set API draft, source, permission and effective-date checks passed.")

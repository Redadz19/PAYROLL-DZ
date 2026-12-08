"""API checks for versioned payroll rule-set drafts and validation."""
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db import models  # noqa: F401
from app.db.models import Organization, Permission, Role, RolePermission, User, UserRole, PayrollPeriod, PayrollRun
from app.db.session import Base, SessionLocal, engine
from app.main import app

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

with SessionLocal() as db:
    organization = Organization(legal_name="Payroll Rules API Test")
    db.add(organization)
    db.flush()
    organization_id = organization.id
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

    edited_payload = {
        **payload,
        "name_ar": "قواعد اختبارية بعد التعديل",
        "calculation_config": {**config, "employee_social_rate": "8"},
    }
    edited = client.patch(
        f"/api/v1/payroll/rules/{rule_id}",
        json=edited_payload,
        headers=admin_headers,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["name_ar"] == "قواعد اختبارية بعد التعديل"
    assert edited.json()["calculation_config"]["employee_social_rate"] == "8"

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
    assert client.patch(
        f"/api/v1/payroll/rules/{rule_id}",
        json=edited_payload,
        headers=admin_headers,
    ).status_code == 409
    assert len(client.get("/api/v1/payroll/rules", headers=reader_headers).json()) == 1

    # Clone a validated ruleset into a new draft with independent statutory switches.
    cloned = client.post(
        f"/api/v1/payroll/rules/{rule_id}/clone-modules",
        headers=admin_headers,
        json={
            "version": "1.1",
            "effective_from": "2026-01-01",
            "effective_to": "2026-12-31",
            "enable_social_security": False,
            "enable_income_tax": True,
        },
    )
    assert cloned.status_code == 201, cloned.text
    assert cloned.json()["status"] == "draft"
    assert cloned.json()["calculation_config"]["enable_social_security"] is False
    assert cloned.json()["calculation_config"]["enable_income_tax"] is True

    both_off_payload = {
        **payload,
        "code": "TEST-BOTH-OFF",
        "calculation_config": {
            "enable_social_security": False,
            "enable_income_tax": False,
        },
    }
    both_off_created = client.post("/api/v1/payroll/rules", json=both_off_payload, headers=admin_headers)
    assert both_off_created.status_code == 201, both_off_created.text
    both_off_id = both_off_created.json()["id"]
    both_off_validated = client.post(
        f"/api/v1/payroll/rules/{both_off_id}/validate",
        json={"verification_note": "اختبار وحدات معطلة؛ لا يمثل قواعد قانونية أو إعداداً إنتاجياً."},
        headers=admin_headers,
    )
    assert both_off_validated.status_code == 200, both_off_validated.text
    assert both_off_validated.json()["calculation_config"]["enable_social_security"] is False
    assert both_off_validated.json()["calculation_config"]["enable_income_tax"] is False

    invalid_flag = client.post(
        "/api/v1/payroll/rules",
        headers=admin_headers,
        json={**payload, "code": "TEST-BAD-FLAG",
              "calculation_config": {**config, "enable_income_tax": "off"}},
    )
    assert invalid_flag.status_code == 201, invalid_flag.text
    invalid_flag_id = invalid_flag.json()["id"]
    invalid_validation = client.post(
        f"/api/v1/payroll/rules/{invalid_flag_id}/validate",
        headers=admin_headers,
        json={"verification_note": "اختبار رفض قيمة منطقية غير صالحة في إعدادات الوحدات."},
    )
    assert invalid_validation.status_code == 422, invalid_validation.text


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


    # A ruleset used by a payroll run is immutable and cannot be deleted.
    with SessionLocal() as db:
        period = PayrollPeriod(
            organization_id=organization_id,
            year=2026,
            month=1,
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
        )
        db.add(period)
        db.flush()
        db.add(PayrollRun(
            period_id=period.id,
            rule_set_id=rule_id,
            sequence=1,
            status="draft",
            rule_snapshot={"code": "TEST-ONLY-2026", "version": "1.0"},
            totals_snapshot={},
        ))
        db.commit()

    assert client.delete(
        f"/api/v1/payroll/rules/{rule_id}", headers=admin_headers
    ).status_code == 409

    # Read-only users cannot delete even an unused draft.
    assert client.delete(
        f"/api/v1/payroll/rules/{invalid_flag_id}", headers=reader_headers
    ).status_code == 403

    deleted_draft = client.delete(
        f"/api/v1/payroll/rules/{invalid_flag_id}", headers=admin_headers
    )
    assert deleted_draft.status_code == 204, deleted_draft.text
    assert client.get(
        f"/api/v1/payroll/rules/{invalid_flag_id}", headers=admin_headers
    ).status_code == 404

    # An approved but genuinely unused ruleset can be removed, with audit logging.
    deleted_validated = client.delete(
        f"/api/v1/payroll/rules/{both_off_id}", headers=admin_headers
    )
    assert deleted_validated.status_code == 204, deleted_validated.text
    assert client.get(
        f"/api/v1/payroll/rules/{both_off_id}", headers=admin_headers
    ).status_code == 404

print("Payroll rule-set API draft, source, permission and effective-date checks passed.")

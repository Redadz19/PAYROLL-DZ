"""Integration checks for monthly payroll runs, frozen payslips and closure."""
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db import models  # noqa: F401
from app.db.models import (
    AttendanceRecord, AuditLog, Employee, EmployeePayComponent, Organization, PayComponent, PayrollRuleSetRecord,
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
    overtime_component = PayComponent(
        organization_id=org.id, code="OVERTIME", name_ar="تعويض ساعات إضافية",
        kind="earning", taxable_for_irg=True, subject_to_social_security=True,
    )
    db.add_all([employee, component, overtime_component])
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
    overtime_rules = PayrollRuleSetRecord(
        organization_id=org.id, code="CYCLE-OVERTIME-TEST", version="1.0",
        name_ar="قواعد ساعات إضافية اختبارية", effective_from=date(2026, 1, 1),
        effective_to=date(2026, 12, 31), status="validated", currency="DZD",
        calculation_config={
            **CONFIG,
            "proration_method": "calendar_days",
            "overtime_payment_component_code": "OVERTIME",
            "overtime_payment_component_name": "تعويض ساعات إضافية",
            "overtime_basis_component_code": "BASE",
            "overtime_hourly_divisor": "160",
            "overtime_multiplier": "1.25",
            "absence_deduction_component_code": "ABSENCE",
            "absence_deduction_component_name": "اقتطاع الغياب غير المدفوع",
            "absence_deduction_basis_component_code": "BASE",
            "absence_deduction_divisor": "calendar_days",
        },
        legal_sources=[{"title": "TEST ONLY", "issuing_authority": "TEST",
                        "legal_reference": "TEST", "effective_date": "2026-01-01"}],
        verification_note="اختبار آلي فقط؛ القاسم والمعامل افتراضيان للاختبار ولا يمثلان قاعدة قانونية.",
    )
    db.add(overtime_rules)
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
    org_id, other_org_id, employee_id, rule_id, overtime_rule_id = org.id, other_org.id, employee.id, rules.id, overtime_rules.id
    db.commit()

with TestClient(app) as client:
    def login(username, password):
        response = client.post("/api/v1/auth/token", data={"username": username, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    admin_headers = login("cycle_admin", "Cycle-Admin-Password!")
    reader_headers = login("cycle_reader", "Cycle-Reader-Password!")

    # Only approved overtime is paid; preview and frozen monthly payslip use identical settings.
    overtime_period = client.post(
        "/api/v1/payroll/periods",
        json={"organization_id": org_id, "year": 2026, "month": 11},
        headers=admin_headers,
    )
    assert overtime_period.status_code == 201, overtime_period.text
    overtime_period_id = overtime_period.json()["id"]
    overtime_attendance = client.post(
        "/api/v1/attendance/records", headers=admin_headers,
        json={"employee_id": employee_id, "work_date": "2026-11-12", "status": "present",
              "worked_hours": "8", "overtime_hours": "2", "absence_days": "0"},
    )
    assert overtime_attendance.status_code == 201, overtime_attendance.text
    overtime_record_id = overtime_attendance.json()["id"]
    assert overtime_attendance.json()["overtime_approved"] is False
    preview_params = {"rule_set_id": overtime_rule_id, "period_start": "2026-11-01", "period_end": "2026-11-30"}
    before_approval = client.get(f"/api/v1/payroll/employees/{employee_id}/preview", params=preview_params, headers=admin_headers)
    assert before_approval.status_code == 200, before_approval.text
    assert not any(item["component_code"] == "OVERTIME" for item in before_approval.json()["items"])
    before_attendance = before_approval.json()["attendance_summary"]
    assert before_attendance["records_count"] == 1
    assert str(before_attendance["worked_hours"]) == "8.00"
    assert str(before_attendance["approved_overtime_hours"]) == "0"
    assert str(before_attendance["pending_overtime_hours"]) == "2.00"
    assert client.post(f"/api/v1/attendance/records/{overtime_record_id}/approve-overtime", headers=reader_headers).status_code == 403
    approved_record = client.post(f"/api/v1/attendance/records/{overtime_record_id}/approve-overtime", headers=admin_headers)
    assert approved_record.status_code == 200, approved_record.text
    assert approved_record.json()["overtime_approved"] is True
    assert client.post(f"/api/v1/attendance/records/{overtime_record_id}/approve-overtime", headers=admin_headers).status_code == 409
    after_approval = client.get(f"/api/v1/payroll/employees/{employee_id}/preview", params=preview_params, headers=admin_headers)
    assert after_approval.status_code == 200, after_approval.text
    overtime_line = next(item for item in after_approval.json()["items"] if item["component_code"] == "OVERTIME")
    assert str(overtime_line["amount"]) == "656.25", overtime_line
    after_attendance = after_approval.json()["attendance_summary"]
    assert str(after_attendance["approved_overtime_hours"]) == "2.00"
    assert str(after_attendance["pending_overtime_hours"]) == "0"
    overtime_run = client.post(f"/api/v1/payroll/periods/{overtime_period_id}/runs", json={"rule_set_id": overtime_rule_id}, headers=admin_headers)
    assert overtime_run.status_code == 201, overtime_run.text
    overtime_run_id = overtime_run.json()["id"]
    overtime_calculated = client.post(f"/api/v1/payroll/runs/{overtime_run_id}/calculate", headers=admin_headers)
    assert overtime_calculated.status_code == 200, overtime_calculated.text
    overtime_slips = client.get(f"/api/v1/payroll/runs/{overtime_run_id}/payslips", headers=admin_headers).json()
    overtime_slip = next(item for item in overtime_slips if item["employee_id"] == employee_id)
    frozen_overtime_line = next(line for line in overtime_slip["lines"] if line["component_code_snapshot"] == "OVERTIME")
    assert str(frozen_overtime_line["amount_snapshot"]) == "656.25"
    overtime_snapshot = next(item for item in overtime_slip["attendance_snapshot"] if item["record_type"] == "overtime_calculation")
    assert overtime_snapshot["hours"] == "2.00"
    assert overtime_snapshot["hourly_divisor"] == "160"
    assert overtime_snapshot["multiplier"] == "1.25"
    assert overtime_snapshot["amount"] == "656.25"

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

    # Attendance records, mid-month hiring proration and unpaid absence deduction.
    with SessionLocal() as db:
        employee_two = db.query(Employee).filter_by(employee_code="CYCLE-002", organization_id=org_id).one()
        base_component = db.query(PayComponent).filter_by(code="BASE", organization_id=org_id).one()
        db.add(EmployeePayComponent(
            employee_id=employee_two.id, pay_component_id=base_component.id,
            amount="30000.00", effective_from=date(2026, 9, 1), effective_to=None,
        ))
        employee_three = Employee(
            organization_id=org_id, employee_code="CYCLE-003",
            first_name_ar="موظف", last_name_ar="منتصف الشهر",
            hire_date=date(2026, 9, 16), employment_status="active",
        )
        terminated_employee = Employee(
            organization_id=org_id, employee_code="CYCLE-006",
            first_name_ar="موظف", last_name_ar="منتهية خدمته",
            hire_date=date(2025, 1, 1), employment_status="terminated",
            employment_end_date=date(2026, 9, 15),
        )
        db.add_all([employee_three, terminated_employee])
        db.flush()
        db.add_all([
            EmployeePayComponent(
                employee_id=employee_three.id, pay_component_id=base_component.id,
                amount="30000.00", effective_from=date(2026, 9, 1), effective_to=None,
            ),
            EmployeePayComponent(
                employee_id=terminated_employee.id, pay_component_id=base_component.id,
                amount="30000.00", effective_from=date(2026, 1, 1), effective_to=None,
            ),
        ])
        proration_rules = PayrollRuleSetRecord(
            organization_id=org_id, code="CYCLE-PRORATION-TEST", version="1.0",
            name_ar="قواعد تناسب وغياب اختبارية", effective_from=date(2026, 1, 1),
            effective_to=date(2026, 12, 31), status="validated", currency="DZD",
            calculation_config={
                **CONFIG,
                "proration_method": "calendar_days",
                "absence_deduction_component_code": "ABSENCE",
                "absence_deduction_component_name": "اقتطاع غياب غير مدفوع",
                "absence_deduction_basis_component_code": "BASE",
                "absence_deduction_divisor": "calendar_days",
            },
            legal_sources=[{"title": "TEST ONLY", "issuing_authority": "TEST",
                            "legal_reference": "TEST", "effective_date": "2026-01-01"}],
            verification_note="اختبار آلي فقط، لا يمثل اعتماداً قانونياً.",
        )
        db.add(proration_rules)
        db.flush()
        employee_two_id, employee_three_id, terminated_employee_id, proration_rule_id = (
            employee_two.id, employee_three.id, terminated_employee.id, proration_rules.id
        )
        db.commit()

    attendance = client.post(
        "/api/v1/attendance/records",
        json={
            "employee_id": employee_three_id, "work_date": "2026-09-20",
            "status": "absent", "absence_days": "1", "is_paid_absence": False,
            "worked_hours": "0", "overtime_hours": "0",
        },
        headers=admin_headers,
    )
    assert attendance.status_code == 201, attendance.text
    attendance_id = attendance.json()["id"]
    assert attendance.json()["absence_days"] == "1.0"
    assert client.post(
        "/api/v1/attendance/records",
        json={
            "employee_id": employee_three_id, "work_date": "2026-09-20",
            "status": "absent", "absence_days": "1", "is_paid_absence": False,
        },
        headers=admin_headers,
    ).status_code == 409
    attendance_list = client.get(
        f"/api/v1/attendance/records?organization_id={org_id}&date_from=2026-09-01&date_to=2026-09-30&employee_id={employee_three_id}",
        headers=admin_headers,
    )
    assert attendance_list.status_code == 200, attendance_list.text
    assert len(attendance_list.json()) == 1
    assert client.get(
        f"/api/v1/attendance/records?organization_id={org_id}&date_from=2026-09-01&date_to=2026-09-30",
        headers=reader_headers,
    ).status_code == 403
    assert client.post(
        "/api/v1/attendance/records",
        json={
            "employee_id": employee_three_id, "work_date": "2026-09-21",
            "status": "present", "absence_days": "1",
        },
        headers=admin_headers,
    ).status_code == 422
    assert client.post(
        "/api/v1/attendance/records",
        json={
            "employee_id": employee_three_id, "work_date": "2026-09-22",
            "status": "absent", "absence_days": "0.5",
        },
        headers=admin_headers,
    ).status_code == 422

    unpaid_leave = client.post(
        "/api/v1/leave-requests",
        json={
            "employee_id": employee_two_id, "leave_type": "unpaid",
            "start_date": "2026-09-10", "end_date": "2026-09-10",
            "requested_days": "1", "is_paid": False,
            "reason": "اختبار ربط الرخصة غير المدفوعة بالأجر",
        },
        headers=admin_headers,
    )
    assert unpaid_leave.status_code == 201, unpaid_leave.text
    leave_id = unpaid_leave.json()["id"]
    approved_leave = client.post(
        f"/api/v1/leave-requests/{leave_id}/approve",
        json={"decision_note": "اعتماد لاختبار التكامل"},
        headers=admin_headers,
    )
    assert approved_leave.status_code == 200, approved_leave.text
    assert approved_leave.json()["status"] == "approved"
    overlapping_attendance = client.post(
        "/api/v1/attendance/records",
        json={
            "employee_id": employee_two_id, "work_date": "2026-09-10",
            "status": "absent", "absence_days": "1", "is_paid_absence": False,
            "worked_hours": "0", "overtime_hours": "0",
        },
        headers=admin_headers,
    )
    assert overlapping_attendance.status_code == 201, overlapping_attendance.text

    september = client.post(
        "/api/v1/payroll/periods",
        json={"organization_id": org_id, "year": 2026, "month": 9},
        headers=admin_headers,
    )
    assert september.status_code == 201, september.text
    leave_preview = client.get(
        f"/api/v1/payroll/employees/{employee_two_id}/preview",
        params={
            "rule_set_id": proration_rule_id,
            "period_start": "2026-09-01",
            "period_end": "2026-09-30",
        },
        headers=admin_headers,
    )
    assert leave_preview.status_code == 200, leave_preview.text
    assert str(leave_preview.json()["other_employee_deductions"]) == "1000.00"
    assert any(item["component_code"] == "ABSENCE" for item in leave_preview.json()["items"])
    leave_attendance = leave_preview.json()["attendance_summary"]
    assert Decimal(str(leave_attendance["unpaid_absence_days"])) == Decimal("1")
    assert leave_attendance["approved_unpaid_leaves_count"] == 1

    preview = client.get(
        f"/api/v1/payroll/employees/{employee_three_id}/preview",
        params={
            "rule_set_id": proration_rule_id,
            "period_start": "2026-09-01",
            "period_end": "2026-09-30",
        },
        headers=admin_headers,
    )
    assert preview.status_code == 200, preview.text
    assert str(preview.json()["gross_earnings"]) == "15000.00"
    # One unpaid absence day within a 15-day employment window deducts 1/15 of the prorated base.
    assert str(preview.json()["other_employee_deductions"]) == "1000.00"

    terminated_preview = client.get(
        f"/api/v1/payroll/employees/{terminated_employee_id}/preview",
        params={
            "rule_set_id": proration_rule_id,
            "period_start": "2026-09-01",
            "period_end": "2026-09-30",
        },
        headers=admin_headers,
    )
    assert terminated_preview.status_code == 200, terminated_preview.text
    assert str(terminated_preview.json()["gross_earnings"]) == "15000.00"

    september_run = client.post(
        f"/api/v1/payroll/periods/{september.json()['id']}/runs",
        json={"rule_set_id": proration_rule_id}, headers=admin_headers,
    )
    assert september_run.status_code == 201, september_run.text
    september_run_id = september_run.json()["id"]
    september_calculation = client.post(
        f"/api/v1/payroll/runs/{september_run_id}/calculate", headers=admin_headers
    )
    assert september_calculation.status_code == 200, september_calculation.text
    assert september_calculation.json()["totals_snapshot"]["gross_earnings"] == "102000.00"
    september_slips = client.get(
        f"/api/v1/payroll/runs/{september_run_id}/payslips", headers=admin_headers
    ).json()
    slip_two = next(item for item in september_slips if item["employee_id"] == employee_two_id)
    assert slip_two["totals_snapshot"]["gross_earnings"] == "30000.00"
    assert slip_two["totals_snapshot"]["other_employee_deductions"] == "1000.00"
    assert any(
        item.get("record_type") == "approved_leave" and item["leave_request_id"] == leave_id
        for item in slip_two["attendance_snapshot"]
    )
    slip_three = next(item for item in september_slips if item["employee_id"] == employee_three_id)
    assert slip_three["totals_snapshot"]["gross_earnings"] == "15000.00"
    assert slip_three["totals_snapshot"]["other_employee_deductions"] == "1000.00"
    assert slip_three["attendance_snapshot"][0]["absence_days"] == "1.0"
    assert any(line["component_code_snapshot"] == "ABSENCE" for line in slip_three["lines"])
    terminated_slip = next(item for item in september_slips if item["employee_id"] == terminated_employee_id)
    assert terminated_slip["totals_snapshot"]["gross_earnings"] == "15000.00"
    assert terminated_slip["totals_snapshot"]["net_payable"] == "13285.00"

    # Overtime after a mid-month hire uses the full monthly base effective on the overtime date,
    # not the already-prorated half-month salary.
    midmonth_overtime = client.post(
        "/api/v1/attendance/records", headers=admin_headers,
        json={"employee_id": employee_three_id, "work_date": "2026-09-24",
              "status": "present", "worked_hours": "8", "overtime_hours": "2", "absence_days": "0"},
    )
    assert midmonth_overtime.status_code == 201, midmonth_overtime.text
    overtime_approval = client.post(
        f"/api/v1/attendance/records/{midmonth_overtime.json()['id']}/approve-overtime",
        headers=admin_headers,
    )
    assert overtime_approval.status_code == 200, overtime_approval.text
    midmonth_overtime_preview = client.get(
        f"/api/v1/payroll/employees/{employee_three_id}/preview",
        params={"rule_set_id": overtime_rule_id, "period_start": "2026-09-01", "period_end": "2026-09-30"},
        headers=admin_headers,
    )
    assert midmonth_overtime_preview.status_code == 200, midmonth_overtime_preview.text
    overtime_line = next(item for item in midmonth_overtime_preview.json()["items"] if item["component_code"] == "OVERTIME")
    assert str(overtime_line["amount"]) == "468.75", overtime_line

    # Declaration worksheets are available only from an approved payroll run.
    assert client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/social-security",
        headers=admin_headers,
    ).status_code == 409
    assert client.post(
        f"/api/v1/payroll/runs/{september_run_id}/approve", headers=admin_headers
    ).status_code == 200
    social_report = client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/social-security",
        headers=admin_headers,
    )
    assert social_report.status_code == 200, social_report.text
    social_data = social_report.json()
    assert social_data["is_official_filing"] is False
    assert social_data["employee_count"] == len(september_slips)
    assert social_data["totals"]["social_security_base"] == sum(
        (Decimal(item["totals_snapshot"]["social_security_base"]) for item in september_slips),
        Decimal("0.00"),
    )
    tax_report = client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/income-tax",
        headers=admin_headers,
    )
    assert tax_report.status_code == 200, tax_report.text
    tax_data = tax_report.json()
    assert tax_data["is_official_filing"] is False
    assert tax_data["employee_count"] == len(september_slips)
    assert tax_data["totals"]["income_tax"] == sum(
        (Decimal(item["totals_snapshot"]["income_tax"]) for item in september_slips),
        Decimal("0.00"),
    )

    # CSV and XLSX exports use the approved run snapshot and write an audit event.
    social_csv = client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/social-security/export?format=csv",
        headers=admin_headers,
    )
    assert social_csv.status_code == 200, social_csv.text
    assert "text/csv" in social_csv.headers["content-type"]
    assert "رقم الموظف" in social_csv.content.decode("utf-8-sig")
    assert "CYCLE-001" in social_csv.content.decode("utf-8-sig")

    tax_xlsx = client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/income-tax/export?format=xlsx",
        headers=admin_headers,
    )
    assert tax_xlsx.status_code == 200, tax_xlsx.text
    assert tax_xlsx.content.startswith(b"PK")
    assert "spreadsheetml.sheet" in tax_xlsx.headers["content-type"]

    assert client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/social-security/export?format=pdf",
        headers=admin_headers,
    ).status_code == 422
    assert client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/social-security/export?format=csv",
        headers=reader_headers,
    ).status_code == 403
    with SessionLocal() as db:
        export_events = db.query(AuditLog).filter_by(
            action="export", entity_type="payroll_declaration",
            entity_id=str(september_run_id),
        ).all()
        assert len(export_events) == 2
        assert all('"official_filing": false' in event.details for event in export_events)

    export_history = client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/exports",
        headers=admin_headers,
    )
    assert export_history.status_code == 200, export_history.text
    history_data = export_history.json()
    assert history_data["count"] == 2
    assert {item["format"] for item in history_data["exports"]} == {"csv", "xlsx"}
    assert all(item["official_filing"] is False for item in history_data["exports"])
    assert client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/exports",
        headers=reader_headers,
    ).status_code == 403
    assert client.get(
        f"/api/v1/payroll/runs/{september_run_id}/declarations/social-security",
        headers=reader_headers,
    ).status_code == 403


    # A payroll version with both statutory modules disabled must preserve gross pay and skip both declaration worksheets.
    no_statutory_rule = client.post(
        "/api/v1/payroll/rules",
        headers=admin_headers,
        json={
            "code": "CYCLE-STATUTORY-OFF",
            "version": "1.0",
            "name_ar": "قواعد اختبارية دون ضمان أو IRG",
            "effective_from": "2026-12-01",
            "effective_to": "2026-12-31",
            "currency": "DZD",
            "calculation_config": {
                "enable_social_security": False,
                "enable_income_tax": False,
            },
            "legal_sources": [{
                "title": "TEST ONLY", "issuing_authority": "TEST",
                "legal_reference": "TEST", "effective_date": "2026-12-01",
            }],
        },
    )
    assert no_statutory_rule.status_code == 201, no_statutory_rule.text
    no_statutory_rule_id = no_statutory_rule.json()["id"]
    assert client.post(
        f"/api/v1/payroll/rules/{no_statutory_rule_id}/validate",
        headers=admin_headers,
        json={"verification_note": "اختبار تكاملي لإيقاف الوحدتين؛ لا يمثل اعتماداً قانونياً."},
    ).status_code == 200
    december = client.post(
        "/api/v1/payroll/periods",
        json={"organization_id": org_id, "year": 2026, "month": 12},
        headers=admin_headers,
    )
    assert december.status_code == 201, december.text
    december_run = client.post(
        f"/api/v1/payroll/periods/{december.json()['id']}/runs",
        json={"rule_set_id": no_statutory_rule_id},
        headers=admin_headers,
    )
    assert december_run.status_code == 201, december_run.text
    december_run_id = december_run.json()["id"]
    assert client.post(
        f"/api/v1/payroll/runs/{december_run_id}/calculate", headers=admin_headers
    ).status_code == 200
    december_slips = client.get(
        f"/api/v1/payroll/runs/{december_run_id}/payslips", headers=admin_headers
    )
    assert december_slips.status_code == 200, december_slips.text
    december_totals = december_slips.json()[0]["totals_snapshot"]
    assert december_totals["gross_earnings"] == "42000.00"
    assert Decimal(str(december_totals["social_security_base"])) == Decimal("0.00")
    assert Decimal(str(december_totals["employee_social_contribution"])) == Decimal("0.00")
    assert Decimal(str(december_totals["employer_social_contribution"])) == Decimal("0.00")
    assert Decimal(str(december_totals["taxable_base"])) == Decimal("0.00")
    assert Decimal(str(december_totals["income_tax"])) == Decimal("0.00")
    assert client.post(
        f"/api/v1/payroll/runs/{december_run_id}/approve", headers=admin_headers
    ).status_code == 200
    assert client.get(
        f"/api/v1/payroll/runs/{december_run_id}/declarations/social-security",
        headers=admin_headers,
    ).status_code == 409
    assert client.get(
        f"/api/v1/payroll/runs/{december_run_id}/declarations/income-tax",
        headers=admin_headers,
    ).status_code == 409

    # Fixed-30 proration: a full month remains the monthly amount; 15 eligible days use 15/30.
    with SessionLocal() as db:
        base_component = db.query(PayComponent).filter_by(code="BASE", organization_id=org_id).one()
        employee_four = Employee(
            organization_id=org_id, employee_code="CYCLE-004",
            first_name_ar="موظف", last_name_ar="أساس ثلاثين",
            hire_date=date(2026, 10, 17), employment_status="active",
        )
        db.add(employee_four)
        db.flush()
        db.add(EmployeePayComponent(
            employee_id=employee_four.id, pay_component_id=base_component.id,
            amount="30000.00", effective_from=date(2026, 10, 1), effective_to=None,
        ))
        fixed_rules = PayrollRuleSetRecord(
            organization_id=org_id, code="CYCLE-FIXED30-TEST", version="1.0",
            name_ar="قواعد أساس 30 اختبارية", effective_from=date(2026, 1, 1),
            effective_to=date(2026, 12, 31), status="validated", currency="DZD",
            calculation_config={
                **CONFIG,
                "proration_method": "fixed_30",
                "absence_deduction_component_code": "ABSENCE",
                "absence_deduction_basis_component_code": "BASE",
                "absence_deduction_divisor": "fixed_30",
            },
            legal_sources=[{"title": "TEST ONLY", "issuing_authority": "TEST",
                            "legal_reference": "TEST", "effective_date": "2026-01-01"}],
            verification_note="اختبار آلي فقط، لا يمثل اعتماداً قانونياً.",
        )
        db.add(fixed_rules)
        db.flush()
        employee_four_id, fixed_rule_id = employee_four.id, fixed_rules.id
        db.commit()
    october = client.post(
        "/api/v1/payroll/periods",
        json={"organization_id": org_id, "year": 2026, "month": 10},
        headers=admin_headers,
    )
    assert october.status_code == 201, october.text
    fixed_preview = client.get(
        f"/api/v1/payroll/employees/{employee_four_id}/preview",
        params={"rule_set_id": fixed_rule_id, "period_start": "2026-10-01", "period_end": "2026-10-31"},
        headers=admin_headers,
    )
    assert fixed_preview.status_code == 200, fixed_preview.text
    assert str(fixed_preview.json()["gross_earnings"]) == "15000.00"

print("Payroll cycles, immutable payslips, attendance, proration, absence deductions and rollback checks passed.")

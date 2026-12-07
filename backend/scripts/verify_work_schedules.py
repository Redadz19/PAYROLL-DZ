"""Integration tests for weekly schedules, punch calculations and organization isolation."""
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
    org_a = Organization(legal_name="Schedule Test Organization A")
    org_b = Organization(legal_name="Schedule Test Organization B")
    db.add_all([org_a, org_b])
    db.flush()
    employee_a = Employee(
        organization_id=org_a.id, employee_code="SCH-A-001",
        first_name_ar="أحمد", last_name_ar="دوام",
    )
    employee_a2 = Employee(
        organization_id=org_a.id, employee_code="SCH-A-002",
        first_name_ar="مريم", last_name_ar="دوام",
    )
    employee_b = Employee(
        organization_id=org_b.id, employee_code="SCH-B-001",
        first_name_ar="سليم", last_name_ar="دوام",
    )
    admin = User(
        username="schedule_admin", password_hash=hash_password("Schedule-Admin-Password!"),
        is_superuser=True, is_active=True,
    )
    reader = User(
        username="schedule_reader", password_hash=hash_password("Schedule-Reader-Password!"),
        organization_id=org_a.id, is_active=True,
    )
    read_perm = Permission(code="hr:read", description="Read HR")
    write_perm = Permission(code="hr:write", description="Write HR")
    role = Role(code="schedule_test_role", name_ar="إدارة الدوام")
    db.add_all([employee_a, employee_a2, employee_b, admin, reader, read_perm, write_perm, role])
    db.flush()
    db.add_all([
        RolePermission(role_id=role.id, permission_id=read_perm.id),
        UserRole(user_id=reader.id, role_id=role.id),
    ])
    org_a_id, org_b_id = org_a.id, org_b.id
    employee_a_id, employee_a2_id, employee_b_id = employee_a.id, employee_a2.id, employee_b.id
    db.commit()

with TestClient(app) as client:
    def login(username, password):
        response = client.post("/api/v1/auth/token", data={"username": username, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    admin_headers = login("schedule_admin", "Schedule-Admin-Password!")
    reader_headers = login("schedule_reader", "Schedule-Reader-Password!")

    # 2026-12-07 is Monday (weekday 0).
    schedule_payload = {
        "organization_id": org_a_id, "employee_id": employee_a_id, "weekday": 0,
        "start_time": "08:00:00", "end_time": "16:00:00",
        "break_minutes": 60, "grace_period_minutes": 10,
        "effective_from": "2026-01-01", "effective_to": None,
    }
    created = client.post("/api/v1/work-schedules", headers=admin_headers, json=schedule_payload)
    assert created.status_code == 201, created.text
    schedule_id = created.json()["id"]
    assert client.post("/api/v1/work-schedules", headers=admin_headers, json=schedule_payload).status_code == 409
    assert client.post("/api/v1/work-schedules", headers=reader_headers, json={
        **schedule_payload, "organization_id": org_b_id,
    }).status_code == 403

    punch = client.post("/api/v1/attendance/punch-in", headers=admin_headers, json={
        "employee_id": employee_a_id, "work_date": "2026-12-07", "check_in_time": "08:20:00",
    })
    assert punch.status_code == 201, punch.text
    record = punch.json()
    record_id = record["id"]
    assert record["late_minutes"] == 10, record
    assert client.post("/api/v1/attendance/punch-in", headers=admin_headers, json={
        "employee_id": employee_a_id, "work_date": "2026-12-07", "check_in_time": "08:25:00",
    }).status_code == 409

    wrong_scope = client.post("/api/v1/attendance/punch-in", headers=reader_headers, json={
        "employee_id": employee_b_id, "work_date": "2026-12-07", "check_in_time": "08:00:00",
    })
    assert wrong_scope.status_code == 403, wrong_scope.text

    checkout = client.post(f"/api/v1/attendance/records/{record_id}/punch-out",
                           headers=admin_headers, json={"check_out_time": "16:30:00"})
    assert checkout.status_code == 200, checkout.text
    result = checkout.json()
    assert result["worked_hours"] == "7.17", result
    assert result["overtime_hours"] == "0.50", result
    assert result["early_leave_minutes"] == 0, result

    # Overtime requires explicit approval, is tenant-scoped and cannot be silently edited.
    assert result["overtime_approved"] is False
    forbidden_approval = client.post(f"/api/v1/attendance/records/{record_id}/approve-overtime", headers=reader_headers)
    assert forbidden_approval.status_code == 403, forbidden_approval.text
    approved_overtime = client.post(f"/api/v1/attendance/records/{record_id}/approve-overtime", headers=admin_headers)
    assert approved_overtime.status_code == 200, approved_overtime.text
    assert approved_overtime.json()["overtime_approved"] is True
    assert approved_overtime.json()["overtime_approved_by_user_id"] is not None
    assert approved_overtime.json()["overtime_approved_at"] is not None
    assert client.post(f"/api/v1/attendance/records/{record_id}/approve-overtime", headers=admin_headers).status_code == 409
    locked_overtime_edit = client.patch(f"/api/v1/attendance/records/{record_id}", headers=admin_headers, json={"overtime_hours": 1.0})
    assert locked_overtime_edit.status_code == 409, locked_overtime_edit.text
    reopened_overtime = client.post(f"/api/v1/attendance/records/{record_id}/reopen-overtime", headers=admin_headers)
    assert reopened_overtime.status_code == 200, reopened_overtime.text
    assert reopened_overtime.json()["overtime_approved"] is False
    assert reopened_overtime.json()["overtime_approved_by_user_id"] is None
    assert client.post(f"/api/v1/attendance/records/{record_id}/punch-out",
                       headers=admin_headers, json={"check_out_time": "16:45:00"}).status_code == 409

    national_holiday = client.post("/api/v1/calendar/exceptions", headers=admin_headers, json={
        "organization_id": None, "exception_date": "2026-12-14",
        "day_type": "holiday", "name_ar": "عطلة وطنية للاختبار",
    })
    assert national_holiday.status_code == 201, national_holiday.text
    organization_workday = client.post("/api/v1/calendar/exceptions", headers=admin_headers, json={
        "organization_id": org_a_id, "exception_date": "2026-12-14",
        "day_type": "working_day", "name_ar": "استثناء عمل للمؤسسة",
    })
    assert organization_workday.status_code == 201, organization_workday.text
    override_punch = client.post("/api/v1/attendance/punch-in", headers=admin_headers, json={
        "employee_id": employee_a_id, "work_date": "2026-12-14", "check_in_time": "08:20:00",
    })
    assert override_punch.status_code == 201, override_punch.text
    assert override_punch.json()["late_minutes"] == 10

    global_holiday = client.post("/api/v1/calendar/exceptions", headers=admin_headers, json={
        "organization_id": None, "exception_date": "2026-12-21",
        "day_type": "holiday", "name_ar": "عطلة وطنية ثانية للاختبار",
    })
    assert global_holiday.status_code == 201, global_holiday.text
    holiday_punch = client.post("/api/v1/attendance/punch-in", headers=admin_headers, json={
        "employee_id": employee_a_id, "work_date": "2026-12-21", "check_in_time": "08:30:00",
    })
    assert holiday_punch.status_code == 201, holiday_punch.text
    assert holiday_punch.json()["late_minutes"] == 0


    employee_specific = client.post("/api/v1/work-schedules", headers=admin_headers, json={
        "organization_id": org_a_id, "employee_id": employee_a2_id, "weekday": 0,
        "start_time": "09:00:00", "end_time": "17:00:00",
        "break_minutes": 30, "grace_period_minutes": 5,
        "effective_from": "2026-01-01", "effective_to": None,
    })
    assert employee_specific.status_code == 201, employee_specific.text
    second_schedule_id = employee_specific.json()["id"]
    # Schedule lifecycle is tenant-scoped, validates merged time ranges, and retains history.
    forbidden_update = client.patch(
        f"/api/v1/work-schedules/{schedule_id}", headers=reader_headers,
        json={"start_time": "07:30:00"},
    )
    assert forbidden_update.status_code == 403, forbidden_update.text
    overlapping_update = client.patch(
        f"/api/v1/work-schedules/{schedule_id}", headers=admin_headers,
        json={"employee_id": employee_a2_id},
    )
    assert overlapping_update.status_code == 409, overlapping_update.text
    invalid_update = client.patch(
        f"/api/v1/work-schedules/{schedule_id}", headers=admin_headers,
        json={"end_time": "07:00:00"},
    )
    assert invalid_update.status_code == 422, invalid_update.text
    updated = client.patch(
        f"/api/v1/work-schedules/{schedule_id}", headers=admin_headers,
        json={"start_time": "07:45:00", "grace_period_minutes": 15},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["start_time"].startswith("07:45")
    deactivated = client.delete(
        f"/api/v1/work-schedules/{schedule_id}", headers=admin_headers,
    )
    assert deactivated.status_code == 200 and deactivated.json()["is_active"] is False, deactivated.text
    assert client.patch(
        f"/api/v1/work-schedules/{schedule_id}", headers=admin_headers,
        json={"start_time": "08:00:00"},
    ).status_code == 409
    second_deactivated = client.delete(
        f"/api/v1/work-schedules/{second_schedule_id}", headers=admin_headers,
    )
    assert second_deactivated.status_code == 200 and second_deactivated.json()["is_active"] is False
    visible_after_deactivation = client.get(
        "/api/v1/work-schedules", headers=reader_headers, params={"organization_id": org_a_id},
    )
    assert visible_after_deactivation.status_code == 200 and visible_after_deactivation.json() == []
    history = client.get(
        "/api/v1/work-schedules", headers=reader_headers,
        params={"organization_id": org_a_id, "include_inactive": "true"},
    )
    assert history.status_code == 200 and len(history.json()) == 2 and all(not item["is_active"] for item in history.json())

    visible = client.get("/api/v1/work-schedules", headers=reader_headers, params={"organization_id": org_a_id})
    assert visible.status_code == 200 and len(visible.json()) == 0, visible.text
    forbidden = client.get("/api/v1/work-schedules", headers=reader_headers, params={"organization_id": org_b_id})
    assert forbidden.status_code == 403, forbidden.text

    # CSV import preview rejects duplicate and unknown employee rows without saving anything.
    csv_content = (
        "employee_code,work_date,check_in_time,check_out_time,status\\n"
        "SCH-A-002,2026-12-08,08:00,16:00,present\\n"
        "SCH-A-002,2026-12-08,08:05,16:00,present\\n"
        "UNKNOWN,2026-12-08,08:00,16:00,present\\n"
    )
    preview = client.post(
        f"/api/v1/attendance/import/preview?organization_id={org_a_id}",
        headers=admin_headers,
        files={"file": ("attendance.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert preview.status_code == 200, preview.text
    preview_data = preview.json()
    assert preview_data["total"] == 3 and preview_data["valid_count"] == 1, preview_data
    assert preview_data["invalid_count"] == 2, preview_data
    assert preview_data["rows"][1]["valid"] is False
    assert preview_data["rows"][2]["valid"] is False
    imported = client.post(
        "/api/v1/attendance/import/commit", headers=admin_headers,
        json={"organization_id": org_a_id, "rows": preview_data["valid_rows"]},
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["created_count"] == 1
    imported_record = client.get(
        "/api/v1/attendance/records", headers=admin_headers,
        params={"organization_id": org_a_id, "date_from": "2026-12-08", "date_to": "2026-12-08"},
    )
    assert imported_record.status_code == 200 and len(imported_record.json()) == 1
    assert imported_record.json()[0]["worked_hours"] == "8.00"
    assert imported_record.json()[0]["overtime_approved"] is False
    duplicate_commit = client.post(
        "/api/v1/attendance/import/commit", headers=admin_headers,
        json={"organization_id": org_a_id, "rows": preview_data["valid_rows"]},
    )
    assert duplicate_commit.status_code == 409, duplicate_commit.text
    denied_preview = client.post(
        f"/api/v1/attendance/import/preview?organization_id={org_b_id}",
        headers=reader_headers,
        files={"file": ("attendance.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert denied_preview.status_code == 403, denied_preview.text


print("Weekly schedules, attendance punches, CSV import preview/commit, deduplication and tenant isolation passed.")

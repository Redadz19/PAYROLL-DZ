"""Integration checks for scoped work-calendar exceptions and scheduled workdays."""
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
from app.api.payroll_cycle_routes import _scheduled_days

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

with SessionLocal() as db:
    org = Organization(legal_name="Calendar Test Organization")
    other = Organization(legal_name="Calendar Other Organization")
    db.add_all([org, other])
    db.flush()
    employee = Employee(organization_id=org.id, employee_code="CAL-001", first_name_ar="موظف", last_name_ar="تقويم")
    other_employee = Employee(organization_id=other.id, employee_code="CAL-002", first_name_ar="موظف", last_name_ar="آخر")
    db.add_all([employee, other_employee])
    db.flush()
    employee_id, other_employee_id = employee.id, other_employee.id
    admin = User(username="calendar_admin", password_hash=hash_password("Calendar-Admin-Password!"),
                 is_superuser=True, is_active=True)
    reader = User(username="calendar_reader", password_hash=hash_password("Calendar-Reader-Password!"),
                  organization_id=org.id, is_active=True)
    read_perm = Permission(code="hr:read", description="Read HR")
    write_perm = Permission(code="hr:write", description="Write HR")
    role = Role(code="calendar_test_role", name_ar="تقويم")
    db.add_all([admin, reader, read_perm, write_perm, role])
    db.flush()
    db.add_all([
        RolePermission(role_id=role.id, permission_id=read_perm.id),
        RolePermission(role_id=role.id, permission_id=write_perm.id),
        UserRole(user_id=reader.id, role_id=role.id),
    ])
    org_id, other_id = org.id, other.id
    db.commit()

with TestClient(app) as client:
    def login(username, password):
        response = client.post("/api/v1/auth/token", data={"username": username, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    admin_headers = login("calendar_admin", "Calendar-Admin-Password!")
    reader_headers = login("calendar_reader", "Calendar-Reader-Password!")

    national = client.post("/api/v1/calendar/exceptions", headers=admin_headers, json={
        "organization_id": None, "exception_date": "2026-07-05",
        "day_type": "holiday", "name_ar": "عطلة وطنية اختبارية",
        "source_reference": "TEST ONLY",
    })
    assert national.status_code == 201, national.text
    assert client.post("/api/v1/calendar/exceptions", headers=admin_headers, json={
        "organization_id": None, "exception_date": "2026-07-05",
        "day_type": "holiday", "name_ar": "تكرار",
    }).status_code == 409

    override = client.post("/api/v1/calendar/exceptions", headers=admin_headers, json={
        "organization_id": org_id, "exception_date": "2026-07-05",
        "day_type": "working_day", "name_ar": "استثناء عمل للمؤسسة",
    })
    assert override.status_code == 201, override.text

    visible = client.get("/api/v1/calendar/exceptions", headers=reader_headers, params={
        "date_from": "2026-07-01", "date_to": "2026-07-31",
    })
    assert visible.status_code == 200, visible.text
    assert len(visible.json()) == 2
    assert client.post("/api/v1/calendar/exceptions", headers=reader_headers, json={
        "organization_id": None, "exception_date": "2026-07-06",
        "day_type": "holiday", "name_ar": "محاولة غير مصرح بها",
    }).status_code == 403
    assert client.post("/api/v1/calendar/exceptions", headers=reader_headers, json={
        "organization_id": other_id, "exception_date": "2026-07-06",
        "day_type": "holiday", "name_ar": "مؤسسة أخرى",
    }).status_code == 403

    # Wednesday-to-Tuesday: Friday/Saturday rest, Sunday holiday, Friday override.
    count = _scheduled_days(
        date(2026, 7, 1), date(2026, 7, 7), [4, 5],
        holiday_dates={date(2026, 7, 5)},
        working_overrides={date(2026, 7, 3)},
    )
    assert count == 5, count

print("Work calendar API scope, duplicate protection, overrides and scheduled-workday checks passed.")

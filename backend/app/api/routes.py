from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.hr_routes import router as hr_router
from app.api.payroll_routes import router as payroll_router
from app.api.payroll_cycle_routes import router as payroll_cycle_router
from app.api.attendance_routes import router as attendance_router
from app.api.attendance_import_routes import router as attendance_import_router
from app.api.calendar_routes import router as calendar_router
from app.api.employee_documents_routes import router as employee_documents_router
from app.api.hr_alerts_routes import router as hr_alerts_router
from app.api.leave_routes import router as leave_router
from app.api.work_schedule_routes import router as work_schedule_router
from app.api.auth_routes import router as auth_router
from app.api.auth_dependencies import require_permissions
from app.db.models import Employee, LeaveRequest, User
from app.api.auth_dependencies import require_hr_access
from app.db.session import get_db

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(hr_router)
api_router.include_router(payroll_router)
api_router.include_router(payroll_cycle_router)
api_router.include_router(attendance_router)
api_router.include_router(attendance_import_router)
api_router.include_router(calendar_router)
api_router.include_router(employee_documents_router)
api_router.include_router(hr_alerts_router)
api_router.include_router(leave_router)
api_router.include_router(work_schedule_router)


@api_router.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "payroll-dz-api"}


@api_router.get("/dashboard/summary", tags=["dashboard"], dependencies=[Depends(require_permissions("hr:read"))])
def dashboard_summary(db: Session = Depends(get_db), current_user: User = Depends(require_hr_access)):
    employee_filter = [] if current_user.is_superuser else [Employee.organization_id == current_user.organization_id]
    total = db.scalar(select(func.count(Employee.id)).where(*employee_filter)) or 0
    active = db.scalar(
        select(func.count(Employee.id)).where(Employee.employment_status == "active", *employee_filter)
    ) or 0
    leave_filter = [] if current_user.is_superuser else [LeaveRequest.organization_id == current_user.organization_id]
    pending_leaves = db.scalar(select(func.count(LeaveRequest.id)).where(LeaveRequest.status == "pending", *leave_filter)) or 0
    return {
        "employees_total": total,
        "employees_active": active,
        "payroll_pending": 0,
        "leave_requests_pending": pending_leaves,
        "payroll_month": None,
        "data_state": "populated" if total else "empty",
    }

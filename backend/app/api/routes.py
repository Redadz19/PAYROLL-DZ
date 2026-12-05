from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.hr_routes import router as hr_router
from app.api.auth_routes import router as auth_router
from app.api.auth_dependencies import require_permissions
from app.db.models import Employee
from app.db.session import get_db

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(hr_router)


@api_router.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "payroll-dz-api"}


@api_router.get("/dashboard/summary", tags=["dashboard"], dependencies=[Depends(require_permissions("hr:read"))])
def dashboard_summary(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count(Employee.id))) or 0
    active = db.scalar(
        select(func.count(Employee.id)).where(Employee.employment_status == "active")
    ) or 0
    return {
        "employees_total": total,
        "employees_active": active,
        "payroll_pending": 0,
        "leave_requests_pending": 0,
        "payroll_month": None,
        "data_state": "populated" if total else "empty",
    }

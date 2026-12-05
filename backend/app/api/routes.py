from fastapi import APIRouter

from app.api.hr_routes import router as hr_router

api_router = APIRouter()
api_router.include_router(hr_router)


@api_router.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "payroll-dz-api"}


@api_router.get("/dashboard/summary", tags=["dashboard"])
def dashboard_summary():
    from fastapi import Depends
    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.models import Employee
    from app.db.session import get_db

    # Retained for compatibility with the first dashboard integration.
    db = next(get_db())
    try:
        total = db.scalar(select(func.count(Employee.id))) or 0
        active = db.scalar(select(func.count(Employee.id)).where(Employee.employment_status == "active")) or 0
        return {
            "employees_total": total,
            "employees_active": active,
            "payroll_pending": 0,
            "leave_requests_pending": 0,
            "payroll_month": None,
            "data_state": "populated" if total else "empty",
        }
    finally:
        db.close()

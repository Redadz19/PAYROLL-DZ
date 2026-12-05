from fastapi import APIRouter
api_router = APIRouter()

@api_router.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "payroll-dz-api"}

@api_router.get("/dashboard/summary", tags=["dashboard"])
def dashboard_summary():
    return {"employees_total": 0, "employees_active": 0, "payroll_pending": 0, "leave_requests_pending": 0, "payroll_month": None, "data_state": "empty"}

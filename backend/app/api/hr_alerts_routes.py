"""Organization-scoped alerts for expiring employee documents and contracts."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_hr_access
from app.db.models import Employee, EmployeeDocument, EmploymentContract, User
from app.db.session import get_db

router = APIRouter(prefix="/hr/alerts", tags=["human-resources-alerts"])


@router.get("/expiring")
def list_expiring_hr_items(
    days: int = Query(default=30, ge=1, le=365),
    kind: str = Query(default="all", pattern="^(all|documents|contracts)$"),
    include_expired: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr_access),
):
    """Return expired items and items expiring within the requested horizon."""
    today = date.today()
    horizon = today + timedelta(days=days)
    organization_filter = [] if current_user.is_superuser else [
        Employee.organization_id == current_user.organization_id
    ]
    items = []

    if kind in ("all", "documents"):
        documents = db.execute(
            select(EmployeeDocument, Employee)
            .join(Employee, Employee.id == EmployeeDocument.employee_id)
            .where(
                EmployeeDocument.is_active.is_(True),
                EmployeeDocument.organization_id == Employee.organization_id,
                EmployeeDocument.expiry_date.is_not(None),
                EmployeeDocument.expiry_date <= horizon,
                *organization_filter,
            )
        ).all()
        for document, employee in documents:
            remaining = (document.expiry_date - today).days
            if remaining < 0 and not include_expired:
                continue
            items.append({
                "id": document.id,
                "kind": "document",
                "title": document.title,
                "category": document.document_type,
                "employee_id": employee.id,
                "employee_code": employee.employee_code,
                "employee_name": f"{employee.first_name_ar} {employee.last_name_ar}",
                "organization_id": employee.organization_id,
                "expiry_date": document.expiry_date,
                "days_remaining": remaining,
                "state": "expired" if remaining < 0 else ("today" if remaining == 0 else "upcoming"),
            })

    if kind in ("all", "contracts"):
        contracts = db.execute(
            select(EmploymentContract, Employee)
            .join(Employee, Employee.id == EmploymentContract.employee_id)
            .where(
                EmploymentContract.status == "active",
                EmploymentContract.end_date.is_not(None),
                EmploymentContract.end_date <= horizon,
                *organization_filter,
            )
        ).all()
        for contract, employee in contracts:
            remaining = (contract.end_date - today).days
            if remaining < 0 and not include_expired:
                continue
            items.append({
                "id": contract.id,
                "kind": "contract",
                "title": contract.contract_type,
                "category": contract.contract_reference,
                "employee_id": employee.id,
                "employee_code": employee.employee_code,
                "employee_name": f"{employee.first_name_ar} {employee.last_name_ar}",
                "organization_id": employee.organization_id,
                "expiry_date": contract.end_date,
                "days_remaining": remaining,
                "state": "expired" if remaining < 0 else ("today" if remaining == 0 else "upcoming"),
            })

    items.sort(key=lambda item: (item["expiry_date"], item["employee_name"], item["kind"]))
    return {
        "as_of": today,
        "days": days,
        "kind": kind,
        "total": len(items),
        "expired": sum(item["state"] == "expired" for item in items),
        "due_today": sum(item["state"] == "today" for item in items),
        "upcoming": sum(item["state"] == "upcoming" for item in items),
        "items": items,
    }

"""Leave request lifecycle with organization isolation and payroll-safe approval."""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_permissions
from app.db.models import AuditLog, Employee, LeaveRequest, User
from app.db.session import get_db
from app.schemas.leave import LeaveDecision, LeaveRequestCreate, LeaveRequestRead

router = APIRouter(prefix="/leave-requests", tags=["leave-requests"])


def _check_scope(user: User, organization_id: int) -> None:
    if not user.is_superuser and user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")


def _audit(db: Session, user: User, request: LeaveRequest, action: str, note: str | None = None) -> None:
    db.add(AuditLog(
        user_id=user.id, organization_id=request.organization_id,
        action=action, entity_type="leave_request", entity_id=str(request.id),
        details=f"{request.leave_type} | {request.start_date}..{request.end_date} | {request.status} | {note or ''}",
    ))


@router.post("", response_model=LeaveRequestRead, status_code=status.HTTP_201_CREATED)
def create_leave_request(
    payload: LeaveRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    employee = db.get(Employee, payload.employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _check_scope(current_user, employee.organization_id)
    overlap = db.scalar(select(LeaveRequest.id).where(
        LeaveRequest.employee_id == employee.id,
        LeaveRequest.status.in_({"pending", "approved"}),
        LeaveRequest.start_date <= payload.end_date,
        LeaveRequest.end_date >= payload.start_date,
    ).limit(1))
    if overlap is not None:
        raise HTTPException(status_code=409, detail="توجد رخصة معلقة أو معتمدة تتداخل مع هذه الفترة")
    record = LeaveRequest(
        organization_id=employee.organization_id, employee_id=employee.id,
        **payload.model_dump(exclude={"employee_id"}), requested_by_user_id=current_user.id,
    )
    db.add(record)
    db.flush()
    _audit(db, current_user, record, "create")
    db.commit()
    db.refresh(record)
    return record


@router.get("", response_model=list[LeaveRequestRead])
def list_leave_requests(
    organization_id: int,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(pending|approved|rejected|cancelled)$"),
    employee_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    _check_scope(current_user, organization_id)
    query = select(LeaveRequest).where(LeaveRequest.organization_id == organization_id)
    if status_filter:
        query = query.where(LeaveRequest.status == status_filter)
    if employee_id is not None:
        query = query.where(LeaveRequest.employee_id == employee_id)
    if date_from is not None:
        query = query.where(LeaveRequest.end_date >= date_from)
    if date_to is not None:
        query = query.where(LeaveRequest.start_date <= date_to)
    return db.scalars(query.order_by(LeaveRequest.start_date.desc(), LeaveRequest.id.desc()).limit(2000)).all()


def _decide(request_id: int, payload: LeaveDecision, db: Session, user: User, decision: str):
    record = db.get(LeaveRequest, request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="طلب الرخصة غير موجود")
    _check_scope(user, record.organization_id)
    if record.status != "pending":
        raise HTTPException(status_code=409, detail="لا يمكن اتخاذ قرار جديد بشأن طلب غير معلق")
    if decision == "approved":
        conflict = db.scalar(select(LeaveRequest.id).where(
            LeaveRequest.id != record.id,
            LeaveRequest.employee_id == record.employee_id,
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= record.end_date,
            LeaveRequest.end_date >= record.start_date,
        ).limit(1))
        if conflict is not None:
            raise HTTPException(status_code=409, detail="توجد رخصة معتمدة أخرى تتداخل مع الفترة")
    record.status = decision
    record.decision_note = payload.decision_note
    record.decided_by_user_id = user.id
    record.decided_at = datetime.now(timezone.utc)
    _audit(db, user, record, decision, payload.decision_note)
    db.commit()
    db.refresh(record)
    return record


@router.post("/{request_id}/approve", response_model=LeaveRequestRead)
def approve_leave_request(
    request_id: int, payload: LeaveDecision,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    return _decide(request_id, payload, db, current_user, "approved")


@router.post("/{request_id}/reject", response_model=LeaveRequestRead)
def reject_leave_request(
    request_id: int, payload: LeaveDecision,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    return _decide(request_id, payload, db, current_user, "rejected")

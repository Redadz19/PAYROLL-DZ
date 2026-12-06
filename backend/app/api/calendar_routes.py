"""Work calendar exceptions with organization isolation and audit history."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_permissions
from app.db.models import AuditLog, Organization, User, WorkCalendarException
from app.db.session import get_db
from app.schemas.calendar import WorkCalendarExceptionCreate, WorkCalendarExceptionRead

router = APIRouter(prefix="/calendar", tags=["work-calendar"])


def _check_scope(user: User, organization_id: int | None) -> None:
    if organization_id is None and not user.is_superuser:
        raise HTTPException(status_code=403, detail="إدارة أيام التقويم العامة متاحة للمشرف الأعلى فقط")
    if organization_id is not None and not user.is_superuser and user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك إدارة تقويم مؤسسة أخرى")


@router.post("/exceptions", response_model=WorkCalendarExceptionRead, status_code=status.HTTP_201_CREATED)
def create_calendar_exception(
    payload: WorkCalendarExceptionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    _check_scope(current_user, payload.organization_id)
    if payload.organization_id is not None and db.get(Organization, payload.organization_id) is None:
        raise HTTPException(status_code=404, detail="المؤسسة غير موجودة")
    duplicate_scope = WorkCalendarException.organization_id.is_(None) if payload.organization_id is None else WorkCalendarException.organization_id == payload.organization_id
    duplicate = db.scalar(select(WorkCalendarException.id).where(
        duplicate_scope, WorkCalendarException.exception_date == payload.exception_date
    ).limit(1))
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="يوجد استثناء تقويم مسجل لهذا التاريخ والنطاق")
    record = WorkCalendarException(**payload.model_dump(), created_by_user_id=current_user.id)
    db.add(record)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="يوجد استثناء تقويم مسجل لهذا التاريخ والنطاق") from exc
    db.add(AuditLog(
        user_id=current_user.id, organization_id=record.organization_id,
        action="create", entity_type="work_calendar_exception", entity_id=str(record.id),
        details=f"{record.exception_date.isoformat()} | {record.day_type} | {record.name_ar}",
    ))
    db.commit()
    db.refresh(record)
    return record


@router.get("/exceptions", response_model=list[WorkCalendarExceptionRead])
def list_calendar_exceptions(
    date_from: date = Query(...),
    date_to: date = Query(...),
    organization_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    if date_to < date_from:
        raise HTTPException(status_code=422, detail="نهاية الفترة تسبق بدايتها")
    if current_user.is_superuser:
        query = select(WorkCalendarException)
        if organization_id is not None:
            query = query.where(or_(
                WorkCalendarException.organization_id == organization_id,
                WorkCalendarException.organization_id.is_(None),
            ))
    else:
        if current_user.organization_id is None:
            raise HTTPException(status_code=403, detail="الحساب غير مرتبط بمؤسسة")
        if organization_id not in (None, current_user.organization_id):
            raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى تقويم مؤسسة أخرى")
        query = select(WorkCalendarException).where(or_(
            WorkCalendarException.organization_id == current_user.organization_id,
            WorkCalendarException.organization_id.is_(None),
        ))
    query = query.where(
        WorkCalendarException.exception_date >= date_from,
        WorkCalendarException.exception_date <= date_to,
    )
    return db.scalars(query.order_by(WorkCalendarException.exception_date).limit(1000)).all()


@router.delete("/exceptions/{exception_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_calendar_exception(
    exception_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    record = db.get(WorkCalendarException, exception_id)
    if record is None:
        raise HTTPException(status_code=404, detail="استثناء التقويم غير موجود")
    _check_scope(current_user, record.organization_id)
    db.add(AuditLog(
        user_id=current_user.id, organization_id=record.organization_id,
        action="delete", entity_type="work_calendar_exception", entity_id=str(record.id),
        details=f"{record.exception_date.isoformat()} | {record.name_ar}",
    ))
    db.delete(record)
    db.commit()
    return None

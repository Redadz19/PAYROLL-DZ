from datetime import date
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_hr_access, require_permissions
from app.core.config import settings
from app.db.models import Employee, EmployeeDocument, User
from app.db.session import get_db
from app.schemas.hr import EmployeeDocumentRead

router = APIRouter(prefix="/hr/employees", tags=["employee-documents"])

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {
    ".pdf": ("application/pdf", lambda b: b.startswith(b"%PDF-")),
    ".png": ("image/png", lambda b: b.startswith(b"\x89PNG\r\n\x1a\n")),
    ".jpg": ("image/jpeg", lambda b: b.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda b: b.startswith(b"\xff\xd8\xff")),
}


def _employee_for_user(db: Session, employee_id: int, user: User) -> Employee:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    if not user.is_superuser and user.organization_id != employee.organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")
    return employee


def _document_for_user(db: Session, document_id: int, user: User) -> EmployeeDocument:
    document = db.get(EmployeeDocument, document_id)
    if document is None or not document.is_active:
        raise HTTPException(status_code=404, detail="الوثيقة غير موجودة")
    if not user.is_superuser and user.organization_id != document.organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى وثائق مؤسسة أخرى")
    return document


@router.post("/{employee_id}/documents", response_model=EmployeeDocumentRead,
             status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_permissions("hr:write"))])
async def upload_employee_document(
    employee_id: int,
    document_type: str = Form(min_length=2, max_length=50),
    title: str = Form(min_length=2, max_length=180),
    issue_date: date | None = Form(default=None),
    expiry_date: date | None = Form(default=None),
    notes: str | None = Form(default=None, max_length=1000),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr_access),
):
    employee = _employee_for_user(db, employee_id, current_user)
    if issue_date and expiry_date and expiry_date < issue_date:
        raise HTTPException(status_code=400, detail="تاريخ انتهاء الوثيقة يسبق تاريخ إصدارها")

    original_name = Path(file.filename or "document").name[:255]
    extension = Path(original_name).suffix.lower()
    allowed = ALLOWED_TYPES.get(extension)
    if allowed is None:
        raise HTTPException(status_code=415, detail="الصيغ المسموحة: PDF وPNG وJPG فقط")

    content = await file.read(MAX_DOCUMENT_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="الملف فارغ")
    if len(content) > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=413, detail="الحد الأقصى لحجم الوثيقة هو 10 ميغابايت")
    expected_type, signature_check = allowed
    if not signature_check(content):
        raise HTTPException(status_code=415, detail="محتوى الملف لا يطابق امتداده")
    if file.content_type and file.content_type not in (expected_type, "application/octet-stream"):
        raise HTTPException(status_code=415, detail="نوع الملف المرسل غير متوافق")

    storage_key = f"{uuid4().hex}{extension}"
    storage_root = Path(settings.documents_storage_dir).resolve()
    storage_root.mkdir(parents=True, exist_ok=True)
    destination = (storage_root / storage_key).resolve()
    if destination.parent != storage_root:
        raise HTTPException(status_code=400, detail="مسار تخزين غير صالح")
    destination.write_bytes(content)

    document = EmployeeDocument(
        organization_id=employee.organization_id,
        employee_id=employee.id,
        document_type=document_type.strip(),
        title=title.strip(),
        original_filename=original_name,
        storage_key=storage_key,
        content_type=expected_type,
        size_bytes=len(content),
        checksum_sha256=sha256(content).hexdigest(),
        issue_date=issue_date,
        expiry_date=expiry_date,
        notes=notes,
        uploaded_by_user_id=current_user.id,
    )
    try:
        db.add(document)
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        destination.unlink(missing_ok=True)
        raise
    return document


@router.get("/{employee_id}/documents", response_model=list[EmployeeDocumentRead])
def list_employee_documents(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr_access),
):
    _employee_for_user(db, employee_id, current_user)
    return db.scalars(
        select(EmployeeDocument)
        .where(EmployeeDocument.employee_id == employee_id, EmployeeDocument.is_active.is_(True))
        .order_by(EmployeeDocument.created_at.desc())
    ).all()


@router.get("/documents/{document_id}/download")
def download_employee_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr_access),
):
    document = _document_for_user(db, document_id, current_user)
    storage_root = Path(settings.documents_storage_dir).resolve()
    path = (storage_root / document.storage_key).resolve()
    if path.parent != storage_root or not path.is_file():
        raise HTTPException(status_code=404, detail="ملف الوثيقة غير متاح")
    return FileResponse(
        path,
        media_type=document.content_type,
        filename=document.original_filename,
        content_disposition_type="attachment",
    )


@router.delete("/documents/{document_id}", response_model=EmployeeDocumentRead,
               dependencies=[Depends(require_permissions("hr:write"))])
def archive_employee_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr_access),
):
    document = _document_for_user(db, document_id, current_user)
    document.is_active = False
    db.commit()
    db.refresh(document)
    return document

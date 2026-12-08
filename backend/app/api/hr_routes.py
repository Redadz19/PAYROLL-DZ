from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Department, Employee, EmployeeAssignment, EmploymentContract, Organization, Position
from app.db.session import get_db
from app.api.auth_dependencies import require_hr_access, require_permissions
from app.db.models import User
from app.schemas.hr import (
    DepartmentCreate, DepartmentRead, EmployeeCreate, EmployeeRead, EmployeeUpdate, EmploymentContractCreate, EmploymentContractRead,
    OrganizationCreate, OrganizationRead, OrganizationUpdate, DepartmentUpdate, PositionCreate, PositionRead, PositionUpdate,
    EmployeeAssignmentCreate, EmployeeAssignmentRead,
)

router = APIRouter(prefix="/hr", tags=["human-resources"], dependencies=[Depends(require_hr_access)])


def _organization_or_404(db: Session, organization_id: int) -> Organization:
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="المؤسسة غير موجودة")
    return organization


@router.post("/organizations", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permissions("users:manage"))])
def create_organization(payload: OrganizationCreate, db: Session = Depends(get_db)):
    organization = Organization(**payload.model_dump())
    db.add(organization)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="رقم التعريف الجبائي مسجل مسبقاً")
    db.refresh(organization)
    return organization


@router.get("/organizations", response_model=list[OrganizationRead])
def list_organizations(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: User = Depends(require_hr_access)):
    limit = min(max(limit, 1), 200)
    query = select(Organization)
    if not current_user.is_superuser:
        query = query.where(Organization.id == current_user.organization_id)
    return db.scalars(query.order_by(Organization.legal_name).offset(skip).limit(limit)).all()


@router.post("/departments", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permissions("hr:write"))])
def create_department(payload: DepartmentCreate, db: Session = Depends(get_db)):
    _organization_or_404(db, payload.organization_id)
    if payload.parent_id is not None:
        parent = db.get(Department, payload.parent_id)
        if parent is None or parent.organization_id != payload.organization_id:
            raise HTTPException(status_code=400, detail="القسم الأب غير صالح أو تابع لمؤسسة أخرى")
    department = Department(**payload.model_dump())
    db.add(department)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="رمز القسم مستخدم داخل المؤسسة")
    db.refresh(department)
    return department


@router.get("/departments", response_model=list[DepartmentRead])
def list_departments(
    organization_id: int,
    skip: int = 0,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    _organization_or_404(db, organization_id)
    _ensure_tenant_access(current_user, organization_id)
    return db.scalars(
        select(Department).where(Department.organization_id == organization_id)
        .order_by(Department.code).offset(skip).limit(min(max(limit, 1), 500))
    ).all()


@router.post("/positions", response_model=PositionRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permissions("hr:write"))])
def create_position(payload: PositionCreate, db: Session = Depends(get_db)):
    _organization_or_404(db, payload.organization_id)
    position = Position(**payload.model_dump())
    db.add(position)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="رمز المنصب مستخدم داخل المؤسسة")
    db.refresh(position)
    return position


@router.get("/positions", response_model=list[PositionRead])
def list_positions(
    organization_id: int,
    skip: int = 0,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    _organization_or_404(db, organization_id)
    _ensure_tenant_access(current_user, organization_id)
    return db.scalars(
        select(Position).where(Position.organization_id == organization_id)
        .order_by(Position.code).offset(skip).limit(min(max(limit, 1), 500))
    ).all()


@router.post("/employees", response_model=EmployeeRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permissions("hr:write"))])
def create_employee(payload: EmployeeCreate, db: Session = Depends(get_db)):
    _organization_or_404(db, payload.organization_id)
    if payload.employment_status in {"terminated", "retired"} and payload.employment_end_date is None:
        raise HTTPException(status_code=422, detail="يجب تحديد تاريخ نهاية الخدمة للموظف المنتهية خدمته أو المتقاعد")
    if payload.employment_end_date and payload.hire_date and payload.employment_end_date < payload.hire_date:
        raise HTTPException(status_code=422, detail="تاريخ نهاية الخدمة يسبق تاريخ التوظيف")
    if payload.department_id is not None:
        department = db.get(Department, payload.department_id)
        if department is None or department.organization_id != payload.organization_id:
            raise HTTPException(status_code=400, detail="القسم غير صالح أو تابع لمؤسسة أخرى")
    if payload.position_id is not None:
        position = db.get(Position, payload.position_id)
        if position is None or position.organization_id != payload.organization_id:
            raise HTTPException(status_code=400, detail="المنصب غير صالح أو تابع لمؤسسة أخرى")
    employee = Employee(**payload.model_dump())
    db.add(employee)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="رقم الموظف أو رقم التعريف الوطني مسجل مسبقاً")
    db.refresh(employee)
    return employee


@router.get("/employees", response_model=list[EmployeeRead])
def list_employees(
    organization_id: int,
    search: str | None = None,
    employment_status: str | None = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    _organization_or_404(db, organization_id)
    query = select(Employee).where(Employee.organization_id == organization_id)
    if search:
        term = f"%{search.strip()}%"
        query = query.where(
            Employee.employee_code.ilike(term)
            | Employee.first_name_ar.ilike(term)
            | Employee.last_name_ar.ilike(term)
            | Employee.national_id.ilike(term)
        )
    if employment_status:
        query = query.where(Employee.employment_status == employment_status)
    return db.scalars(
        query.order_by(Employee.last_name_ar, Employee.first_name_ar)
        .offset(skip).limit(min(max(limit, 1), 500))
    ).all()


@router.patch("/employees/{employee_id}", response_model=EmployeeRead, dependencies=[Depends(require_permissions("hr:write"))])
def update_employee(employee_id: int, payload: EmployeeUpdate, db: Session = Depends(get_db)):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    changes = payload.model_dump(exclude_unset=True)
    for required_field in ("employee_code", "first_name_ar", "last_name_ar", "employment_status"):
        if required_field in changes and changes[required_field] is None:
            raise HTTPException(status_code=422, detail=f"الحقل {required_field} لا يقبل قيمة فارغة")
    if changes.get("department_id") is not None:
        department = db.get(Department, changes["department_id"])
        if department is None or department.organization_id != employee.organization_id:
            raise HTTPException(status_code=400, detail="القسم غير صالح أو تابع لمؤسسة أخرى")
    if changes.get("position_id") is not None:
        position = db.get(Position, changes["position_id"])
        if position is None or position.organization_id != employee.organization_id:
            raise HTTPException(status_code=400, detail="المنصب غير صالح أو تابع لمؤسسة أخرى")
    next_status = changes.get("employment_status", employee.employment_status)
    next_end_date = changes.get("employment_end_date", employee.employment_end_date)
    next_hire_date = changes.get("hire_date", employee.hire_date)
    if next_status in {"terminated", "retired"} and next_end_date is None:
        raise HTTPException(status_code=422, detail="يجب تحديد تاريخ نهاية الخدمة للموظف المنتهية خدمته أو المتقاعد")
    if next_end_date and next_hire_date and next_end_date < next_hire_date:
        raise HTTPException(status_code=422, detail="تاريخ نهاية الخدمة يسبق تاريخ التوظيف")
    for field, value in changes.items():
        setattr(employee, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="رقم الموظف أو رقم التعريف الوطني مستخدم مسبقاً")
    db.refresh(employee)
    return employee


@router.get("/employees/{employee_id}", response_model=EmployeeRead)
def get_employee(employee_id: int, db: Session = Depends(get_db)):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    return employee


@router.get("/summary", tags=["dashboard"])
def hr_summary(db: Session = Depends(get_db), current_user: User = Depends(require_hr_access)):
    employee_filter = [] if current_user.is_superuser else [Employee.organization_id == current_user.organization_id]
    organization_filter = [] if current_user.is_superuser else [Organization.id == current_user.organization_id]
    total = db.scalar(select(func.count(Employee.id)).where(*employee_filter)) or 0
    active = db.scalar(
        select(func.count(Employee.id)).where(Employee.employment_status == "active", *employee_filter)
    ) or 0
    organizations = db.scalar(select(func.count(Organization.id)).where(*organization_filter)) or 0
    return {
        "organizations_total": organizations,
        "employees_total": total,
        "employees_active": active,
        "employees_inactive": total - active,
        "data_state": "populated" if total or organizations else "empty",
    }


@router.post("/employees/{employee_id}/contracts", response_model=EmploymentContractRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permissions("hr:write"))])
def create_employment_contract(
    employee_id: int,
    payload: EmploymentContractCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr_access),
):
    if payload.employee_id != employee_id:
        raise HTTPException(status_code=400, detail="معرّف الموظف في المسار والطلب غير متطابق")
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_tenant_access(current_user, employee.organization_id)
    if payload.end_date is not None and payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="تاريخ نهاية العقد يسبق تاريخ بدايته")
    contract = EmploymentContract(**payload.model_dump())
    db.add(contract)
    db.commit()
    db.refresh(contract)
    return contract


@router.get("/employees/{employee_id}/contracts", response_model=list[EmploymentContractRead])
def list_employment_contracts(employee_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_hr_access)):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_tenant_access(current_user, employee.organization_id)
    return db.scalars(
        select(EmploymentContract)
        .where(EmploymentContract.employee_id == employee_id)
        .order_by(EmploymentContract.start_date.desc())
    ).all()


def _ensure_tenant_access(current_user: User, organization_id: int) -> None:
    if not current_user.is_superuser and current_user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")


@router.patch("/organizations/{organization_id}", response_model=OrganizationRead, dependencies=[Depends(require_permissions("users:manage"))])
def update_organization(organization_id: int, payload: OrganizationUpdate, db: Session = Depends(get_db)):
    organization = _organization_or_404(db, organization_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(organization, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="رقم التعريف الجبائي مسجل مسبقاً")
    db.refresh(organization)
    return organization


@router.delete("/organizations/{organization_id}", response_model=OrganizationRead, dependencies=[Depends(require_permissions("users:manage"))])
def archive_organization(organization_id: int, db: Session = Depends(get_db)):
    organization = _organization_or_404(db, organization_id)
    organization.is_active = False
    db.commit()
    db.refresh(organization)
    return organization


@router.patch("/departments/{department_id}", response_model=DepartmentRead, dependencies=[Depends(require_permissions("hr:write"))])
def update_department(department_id: int, payload: DepartmentUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_hr_access)):
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=404, detail="القسم غير موجود")
    _ensure_tenant_access(current_user, department.organization_id)
    changes = payload.model_dump(exclude_unset=True)
    if "parent_id" in changes and changes["parent_id"] is not None:
        parent = db.get(Department, changes["parent_id"])
        if parent is None or parent.organization_id != department.organization_id or parent.id == department.id:
            raise HTTPException(status_code=400, detail="القسم الأب غير صالح")
    for field, value in changes.items():
        setattr(department, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="رمز القسم مستخدم داخل المؤسسة")
    db.refresh(department)
    return department


@router.delete("/departments/{department_id}", response_model=DepartmentRead, dependencies=[Depends(require_permissions("hr:write"))])
def archive_department(department_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_hr_access)):
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=404, detail="القسم غير موجود")
    _ensure_tenant_access(current_user, department.organization_id)
    department.is_active = False
    db.commit()
    db.refresh(department)
    return department


@router.patch("/positions/{position_id}", response_model=PositionRead, dependencies=[Depends(require_permissions("hr:write"))])
def update_position(position_id: int, payload: PositionUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_hr_access)):
    position = db.get(Position, position_id)
    if position is None:
        raise HTTPException(status_code=404, detail="المنصب غير موجود")
    _ensure_tenant_access(current_user, position.organization_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(position, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="رمز المنصب مستخدم داخل المؤسسة")
    db.refresh(position)
    return position


@router.delete("/positions/{position_id}", response_model=PositionRead, dependencies=[Depends(require_permissions("hr:write"))])
def archive_position(position_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_hr_access)):
    position = db.get(Position, position_id)
    if position is None:
        raise HTTPException(status_code=404, detail="المنصب غير موجود")
    _ensure_tenant_access(current_user, position.organization_id)
    position.is_active = False
    db.commit()
    db.refresh(position)
    return position



@router.post(
    "/employees/{employee_id}/assignments",
    response_model=EmployeeAssignmentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permissions("hr:write"))],
)
def create_employee_assignment(
    employee_id: int,
    payload: EmployeeAssignmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr_access),
):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_tenant_access(current_user, employee.organization_id)
    if payload.effective_to is not None and payload.effective_to < payload.effective_from:
        raise HTTPException(status_code=400, detail="تاريخ نهاية التكليف يسبق تاريخ بدايته")
    if payload.department_id is not None:
        department = db.get(Department, payload.department_id)
        if department is None or department.organization_id != employee.organization_id:
            raise HTTPException(status_code=400, detail="القسم غير صالح أو تابع لمؤسسة أخرى")
    if payload.position_id is not None:
        position = db.get(Position, payload.position_id)
        if position is None or position.organization_id != employee.organization_id:
            raise HTTPException(status_code=400, detail="المنصب غير صالح أو تابع لمؤسسة أخرى")

    latest = db.scalar(
        select(EmployeeAssignment)
        .where(EmployeeAssignment.employee_id == employee_id)
        .order_by(EmployeeAssignment.effective_from.desc(), EmployeeAssignment.id.desc())
        .limit(1)
    )
    if latest is not None and payload.effective_from <= latest.effective_from:
        raise HTTPException(
            status_code=409,
            detail="يجب أن يكون تاريخ سريان التعيين الجديد لاحقاً لآخر تعيين مسجل",
        )
    if latest is not None and latest.effective_to is not None and latest.effective_to >= payload.effective_from:
        raise HTTPException(
            status_code=409,
            detail="فترة التعيين الجديدة تتداخل مع فترة تعيين مسجلة",
        )

    if latest is not None and latest.effective_to is None:
        from datetime import timedelta
        latest.effective_to = payload.effective_from - timedelta(days=1)

    assignment = EmployeeAssignment(employee_id=employee_id, **payload.model_dump())
    db.add(assignment)

    # Keep current directory fields in the same transaction when the assignment is already effective.
    from datetime import date as date_type
    if payload.effective_from <= date_type.today():
        employee.department_id = payload.department_id
        employee.position_id = payload.position_id
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="تعذر حفظ سجل التعيين بسبب تعارض في البيانات")
    db.refresh(assignment)
    return assignment


@router.get(
    "/employees/{employee_id}/assignments",
    response_model=list[EmployeeAssignmentRead],
)
def list_employee_assignments(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr_access),
):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_tenant_access(current_user, employee.organization_id)
    return db.scalars(
        select(EmployeeAssignment)
        .where(EmployeeAssignment.employee_id == employee_id)
        .order_by(EmployeeAssignment.effective_from.desc(), EmployeeAssignment.id.desc())
    ).all()

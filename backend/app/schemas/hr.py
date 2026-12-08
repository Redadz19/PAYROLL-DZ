from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OrganizationCreate(BaseModel):
    legal_name: str = Field(min_length=2, max_length=200)
    trade_name: str | None = Field(default=None, max_length=200)
    tax_id: str | None = Field(default=None, max_length=40)
    registration_number: str | None = Field(default=None, max_length=60)
    address: str | None = None
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = None


class OrganizationRead(ORMModel):
    id: int
    legal_name: str
    trade_name: str | None
    tax_id: str | None
    registration_number: str | None
    address: str | None
    phone: str | None
    email: str | None
    is_active: bool
    created_at: datetime


class DepartmentCreate(BaseModel):
    organization_id: int
    code: str = Field(min_length=1, max_length=30)
    name_ar: str = Field(min_length=1, max_length=160)
    name_fr: str | None = Field(default=None, max_length=160)
    parent_id: int | None = None


class DepartmentRead(ORMModel):
    id: int
    organization_id: int
    parent_id: int | None
    code: str
    name_ar: str
    name_fr: str | None
    is_active: bool


class PositionCreate(BaseModel):
    organization_id: int
    code: str = Field(min_length=1, max_length=30)
    title_ar: str = Field(min_length=1, max_length=160)
    title_fr: str | None = Field(default=None, max_length=160)


class PositionRead(ORMModel):
    id: int
    organization_id: int
    code: str
    title_ar: str
    title_fr: str | None
    is_active: bool


class EmployeeCreate(BaseModel):
    organization_id: int
    employee_code: str = Field(min_length=1, max_length=40)
    first_name_ar: str = Field(min_length=1, max_length=100)
    last_name_ar: str = Field(min_length=1, max_length=100)
    national_id: str | None = Field(default=None, max_length=30)
    first_name_fr: str | None = Field(default=None, max_length=100)
    last_name_fr: str | None = Field(default=None, max_length=100)
    date_of_birth: date | None = None
    hire_date: date | None = None
    employment_end_date: date | None = None
    department_id: int | None = None
    position_id: int | None = None
    email: str | None = None
    phone: str | None = None
    employment_status: str = Field(default="active", pattern="^(active|suspended|terminated|retired)$")
    notes: str | None = None


class EmployeeRead(ORMModel):
    id: int
    organization_id: int
    department_id: int | None
    position_id: int | None
    employee_code: str
    national_id: str | None
    first_name_ar: str
    last_name_ar: str
    first_name_fr: str | None
    last_name_fr: str | None
    date_of_birth: date | None
    hire_date: date | None
    employment_end_date: date | None
    email: str | None
    phone: str | None
    employment_status: str
    created_at: datetime


class EmploymentContractCreate(BaseModel):
    employee_id: int
    contract_reference: str | None = Field(default=None, max_length=60)
    contract_type: str = Field(min_length=1, max_length=40)
    start_date: date
    end_date: date | None = None
    weekly_hours: Decimal | None = Field(default=None, gt=0, le=168)
    contractual_base_salary: Decimal | None = Field(default=None, ge=0)
    status: str = Field(default="active", pattern="^(active|expired|terminated|suspended)$")
    notes: str | None = None


class EmploymentContractRead(ORMModel):
    id: int
    employee_id: int
    contract_reference: str | None
    contract_type: str
    start_date: date
    end_date: date | None
    weekly_hours: Decimal | None
    contractual_base_salary: Decimal | None
    status: str
    created_at: datetime


class EmployeeUpdate(BaseModel):
    employee_code: str | None = Field(default=None, min_length=1, max_length=40)
    first_name_ar: str | None = Field(default=None, min_length=1, max_length=100)
    last_name_ar: str | None = Field(default=None, min_length=1, max_length=100)
    first_name_fr: str | None = Field(default=None, max_length=100)
    last_name_fr: str | None = Field(default=None, max_length=100)
    national_id: str | None = Field(default=None, max_length=30)
    date_of_birth: date | None = None
    hire_date: date | None = None
    employment_end_date: date | None = None
    department_id: int | None = None
    position_id: int | None = None
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    employment_status: str | None = Field(default=None, pattern="^(active|suspended|terminated|retired)$")
    notes: str | None = None


class OrganizationUpdate(BaseModel):
    legal_name: str | None = Field(default=None, min_length=2, max_length=200)
    trade_name: str | None = Field(default=None, max_length=200)
    tax_id: str | None = Field(default=None, max_length=40)
    registration_number: str | None = Field(default=None, max_length=60)
    address: str | None = None
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    is_active: bool | None = None


class DepartmentUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=30)
    name_ar: str | None = Field(default=None, min_length=1, max_length=160)
    name_fr: str | None = Field(default=None, max_length=160)
    parent_id: int | None = None
    is_active: bool | None = None


class PositionUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=30)
    title_ar: str | None = Field(default=None, min_length=1, max_length=160)
    title_fr: str | None = Field(default=None, max_length=160)
    is_active: bool | None = None



class EmployeeAssignmentCreate(BaseModel):
    department_id: int | None = None
    position_id: int | None = None
    effective_from: date
    effective_to: date | None = None
    reason: str | None = Field(default=None, max_length=250)


class EmployeeAssignmentRead(ORMModel):
    id: int
    employee_id: int
    department_id: int | None
    position_id: int | None
    effective_from: date
    effective_to: date | None
    reason: str | None
    created_at: datetime


class EmployeeDocumentRead(ORMModel):
    id: int
    organization_id: int
    employee_id: int
    document_type: str
    title: str
    original_filename: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    issue_date: date | None
    expiry_date: date | None
    notes: str | None
    is_active: bool
    created_at: datetime

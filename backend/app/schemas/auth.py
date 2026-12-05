from pydantic import BaseModel, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)
    email: str | None = Field(default=None, max_length=254)
    organization_id: int | None = None
    is_active: bool = True


class UserRead(BaseModel):
    id: int
    username: str
    email: str | None
    organization_id: int | None
    is_active: bool
    is_superuser: bool


class RoleRead(BaseModel):
    id: int
    code: str
    name_ar: str
    description: str | None


class AssignRoles(BaseModel):
    role_ids: list[int] = Field(max_length=30)


class CurrentUserRead(UserRead):
    permissions: list[str]

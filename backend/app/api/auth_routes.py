from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import Organization, Permission, Role, RolePermission, User, UserRole
from app.db.session import get_db
from app.api.auth_dependencies import get_current_active_user, require_permissions
from app.schemas.auth import AssignRoles, CurrentUserRead, RoleRead, UserCreate, UserRead

router = APIRouter(tags=["authentication"])


@router.post("/auth/token")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == form.username))
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="اسم المستخدم أو كلمة المرور غير صحيحة",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {
        "access_token": create_access_token(str(user.id)),
        "token_type": "bearer",
        "expires_in": 60 * __import__("app.core.config", fromlist=["settings"]).settings.access_token_expire_minutes,
    }


@router.get("/auth/me", response_model=CurrentUserRead)
def current_user_profile(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    permissions = db.scalars(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == current_user.id)
    ).all()
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "organization_id": current_user.organization_id,
        "is_active": current_user.is_active,
        "is_superuser": current_user.is_superuser,
        "permissions": sorted(set(permissions) | ({"*"} if current_user.is_superuser else set())),
    }


@router.post("/admin/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permissions("users:manage")),
):
    if payload.organization_id is not None and db.get(Organization, payload.organization_id) is None:
        raise HTTPException(status_code=404, detail="المؤسسة غير موجودة")
    user = User(
        username=payload.username,
        email=payload.email,
        organization_id=payload.organization_id,
        password_hash=hash_password(payload.password),
        is_active=payload.is_active,
        is_superuser=False,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="اسم المستخدم أو البريد الإلكتروني مستخدم مسبقاً")
    db.refresh(user)
    return user


@router.get("/admin/roles", response_model=list[RoleRead])
def list_roles(
    db: Session = Depends(get_db),
    _: User = Depends(require_permissions("users:manage")),
):
    return db.scalars(select(Role).order_by(Role.code)).all()


@router.put("/admin/users/{user_id}/roles", status_code=status.HTTP_204_NO_CONTENT)
def set_user_roles(
    user_id: int,
    payload: AssignRoles,
    db: Session = Depends(get_db),
    _: User = Depends(require_permissions("users:manage")),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="المستخدم غير موجود")
    roles = db.scalars(select(Role).where(Role.id.in_(payload.role_ids))).all() if payload.role_ids else []
    if len(roles) != len(set(payload.role_ids)):
        raise HTTPException(status_code=400, detail="تتضمن القائمة دوراً غير موجود")
    db.query(UserRole).filter(UserRole.user_id == user_id).delete()
    for role in roles:
        db.add(UserRole(user_id=user_id, role_id=role.id))
    db.commit()
    return None

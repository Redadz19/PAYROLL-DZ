from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Employee, Permission, RolePermission, User, UserRole
from app.db.session import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")


def get_current_active_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    from app.core.security import decode_access_token

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="بيانات الدخول غير صالحة أو انتهت صلاحية الجلسة",
        headers={"WWW-Authenticate": "Bearer"},
    )
    subject = decode_access_token(token)
    if subject is None or not subject.isdigit():
        raise unauthorized
    user = db.get(User, int(subject))
    if user is None or not user.is_active:
        raise unauthorized
    return user


def require_permissions(*permission_codes: str) -> Callable:
    def dependency(
        current_user: User = Depends(get_current_active_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.is_superuser:
            return current_user
        granted = set(
            db.scalars(
                select(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .join(UserRole, UserRole.role_id == RolePermission.role_id)
                .where(UserRole.user_id == current_user.id)
            ).all()
        )
        if not set(permission_codes).issubset(granted):
            raise HTTPException(status_code=403, detail="ليست لديك الصلاحيات اللازمة")
        return current_user

    return dependency


async def require_hr_access(
    request: Request,
    current_user: User = Depends(require_permissions("hr:read")),
    db: Session = Depends(get_db),
) -> User:
    """Enforce tenant scope for HR endpoints; superusers may cross organizations."""
    if current_user.is_superuser:
        return current_user
    if current_user.organization_id is None:
        raise HTTPException(status_code=403, detail="هذا الحساب غير مرتبط بمؤسسة")

    target_org = request.path_params.get("organization_id") or request.query_params.get("organization_id")
    employee_id = request.path_params.get("employee_id")
    if employee_id is not None:
        employee = db.get(Employee, int(employee_id))
        if employee is not None and employee.organization_id != current_user.organization_id:
            raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")

    if target_org is None and request.method in {"POST", "PUT", "PATCH"}:
        try:
            body = await request.json()
            target_org = body.get("organization_id") if isinstance(body, dict) else None
        except Exception:
            target_org = None

    if target_org is not None and int(target_org) != current_user.organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")

    # Creating an organization is reserved for users:manage, so this route
    # intentionally has no tenant organization id in its payload.
    return current_user

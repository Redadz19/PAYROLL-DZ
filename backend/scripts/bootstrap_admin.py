"""Create the first PAYROLL-DZ superuser and seed standard HR roles.

Run from backend/: python scripts/bootstrap_admin.py
This script never prints or stores the supplied password in plaintext.
"""
from getpass import getpass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import Permission, Role, RolePermission, User
from app.db.session import Base, SessionLocal, engine
from app.db import models  # noqa: F401


PERMISSIONS = {
    "hr:read": "عرض بيانات الموارد البشرية",
    "hr:write": "إضافة وتعديل بيانات الموارد البشرية",
    "users:manage": "إدارة المستخدمين والأدوار",
}
ROLE_DEFINITIONS = {
    "hr_admin": ("مسؤول الموارد البشرية", set(PERMISSIONS) - {"users:manage"}),
    "hr_reader": ("قارئ بيانات الموارد البشرية", {"hr:read"}),
}


def main():
    if input("إنشاء/تهيئة مدير PAYROLL-DZ الأول؟ اكتب YES للمتابعة: ").strip() != "YES":
        print("تم الإلغاء.")
        return
    username = input("اسم المستخدم: ").strip()
    if len(username) < 3:
        raise SystemExit("اسم المستخدم يجب أن يتكون من 3 أحرف على الأقل.")
    password = getpass("كلمة المرور (12 حرفاً على الأقل): ")
    confirmation = getpass("أعد كلمة المرور: ")
    if len(password) < 12 or password != confirmation:
        raise SystemExit("كلمة المرور غير مطابقة أو أقصر من 12 حرفاً.")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.username == username))
        if existing is not None:
            raise SystemExit("اسم المستخدم موجود مسبقاً؛ لم يتم تغيير أي حساب.")
        for code, description in PERMISSIONS.items():
            if db.scalar(select(Permission).where(Permission.code == code)) is None:
                db.add(Permission(code=code, description=description))
        for code, (name_ar, _) in ROLE_DEFINITIONS.items():
            if db.scalar(select(Role).where(Role.code == code)) is None:
                db.add(Role(code=code, name_ar=name_ar, is_system=True))
        db.commit()
        permission_by_code = {p.code: p for p in db.scalars(select(Permission)).all()}
        role_by_code = {r.code: r for r in db.scalars(select(Role)).all()}
        for role_code, (_, permission_codes) in ROLE_DEFINITIONS.items():
            role = role_by_code[role_code]
            existing_ids = set(db.scalars(select(RolePermission.permission_id).where(RolePermission.role_id == role.id)).all())
            for permission_code in permission_codes:
                permission = permission_by_code[permission_code]
                if permission.id not in existing_ids:
                    db.add(RolePermission(role_id=role.id, permission_id=permission.id))
        db.add(User(username=username, password_hash=hash_password(password), is_active=True, is_superuser=True))
        db.commit()
    print("تم إنشاء المدير الأول وإعداد الأدوار القياسية بنجاح.")


if __name__ == "__main__":
    main()

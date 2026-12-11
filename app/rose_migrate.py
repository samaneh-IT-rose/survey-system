# -*- coding: utf-8 -*-
"""بازنشانی یک‌بارهٔ رمز کاربران + تعیین نقش گروه‌ها — نسخهٔ 1.13.0.

این ماژول فقط یک‌بار پس از به‌روزرسانی اجرا می‌شود (اسکریپت
update-windows.ps1 با فایل نشانگر data\rose1234.done از اجرای دوباره
جلوگیری می‌کند تا رمز جدیدی که کاربران برای خودشان می‌سازند خراب نشود):

۱) نقش هر کاربرِ عادی بر اساس «سمت/گروه سازمانی» او (position) تعیین می‌شود:
     - سمت دارای «مسئول» (مثل مسئولین اجرایی) → مسئول اجرایی
     - سمت دارای «کلینیک» → مدیر کلینیک
     - سمت دارای «مشاور» → مشاور
   فقط کاربرانِ با نقش عمومی (operator/viewer/...) عوض می‌شوند؛ مدیر سامانه
   و کسی که مدیر دستی نقش خاصی برایش ساخته، دست‌نخورده می‌ماند.

۲) رمز همهٔ کاربران عادی (غیرمدیر) به rose1234 بازنشانی می‌شود و
   must_change_password=True می‌گیرد تا در اولین ورود رمز خودشان را بسازند.
   رمز مدیر سامانه عوض نمی‌شود.

استفاده:
    python -m app.rose_migrate [--password rose1234]

عملیات idempotent است — اجرای دوباره همان خروجی را می‌دهد.
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

from .constants import LEVEL_ADMIN, ROLE_ADMIN, ROLE_CLINIC_MANAGER, ROLE_COUNSELOR, ROLE_EXEC_MANAGER
from .database import Base, SessionLocal, engine
from .models import User
from .services.roles import ensure_roles
from .utils.security import hash_password

# نقش‌های عمومی قدیمی — فقط این‌ها بر اساس سمت بازنویسی می‌شوند
GENERIC_ROLES = {"operator", "data_entry", "supervisor", "reporter", "viewer"}

DEFAULT_PASSWORD = "rose1234"


def role_for_position(position: str) -> str | None:
    """نقش مناسب بر اساس متن سمت/گروه — None یعنی تغییر نکن."""
    p = (position or "").strip()
    if not p:
        return None
    if "کلینیک" in p:
        return ROLE_CLINIC_MANAGER
    if "مشاور" in p:
        return ROLE_COUNSELOR
    if "مسئول" in p:
        return ROLE_EXEC_MANAGER
    return None


def run(password: str = DEFAULT_PASSWORD) -> dict:
    """اجرای دو گام مهاجرت — خروجی: شمارنده‌ها برای گزارش."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        ensure_roles(db)

        roles_changed = 0
        passwords_reset = 0

        users = list(db.scalars(select(User)).all())
        for u in users:
            if u.is_admin_level or u.role == ROLE_ADMIN or u.level == LEVEL_ADMIN:
                continue  # مدیر سامانه دست‌نخورده می‌ماند

            # ۱) نقش بر اساس سمت — فقط اگر الان نقش عمومی دارد
            target = role_for_position(u.position)
            if target and u.role in GENERIC_ROLES and u.role != target:
                u.role = target
                u.permissions = ""  # دسترسی‌های پیش‌فرض نقش جدید
                roles_changed += 1

            # ۲) بازنشانی رمز به rose1234 + تغییر اجباری در اولین ورود
            u.password_hash = hash_password(password)
            u.must_change_password = True
            passwords_reset += 1

        db.commit()
        from .utils.activity import log_activity

        log_activity(
            db,
            None,
            None,
            "rose_migrate",
            f"بازنشانی رمز {passwords_reset} کاربر به رمز یکسان + تعیین نقش گروهی برای {roles_changed} کاربر",
            username_override="system",
        )
        return {"roles_changed": roles_changed, "passwords_reset": passwords_reset}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.rose_migrate",
        description="یک‌بار: نقش گروه‌ها از سمت کاربران + بازنشانی رمز همهٔ کاربران عادی به رمز یکسان",
    )
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="رمز یکسان جدید (پیش‌فرض: rose1234)")
    args = parser.parse_args(argv)

    if len(args.password) < 6:
        print("✖ رمز باید حداقل ۶ نویسه باشد.")
        return 1

    res = run(args.password)
    print(f"✔ {res['passwords_reset']} کاربر عادی رمزشان به «{args.password}» بازنشانی شد (با تغییر اجباری در اولین ورود).")
    print(f"✔ نقش گروهی برای {res['roles_changed']} کاربر بر اساس سمت سازمانی تعیین شد.")
    print("  رمز مدیر سامانه عوض نشده است.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""احراز هویت و سطوح دسترسی — قلب فاز کاربران.

لایه‌های کنترل دسترسی (از بالا به پایین):
۱) ورود به سامانه (سشن کوکی فعال) — همهٔ گاردها
۲) سطح کاربری: «مدیر سامانه» همه‌چیز؛ «کاربر سامانه» بر اساس نقش/دسترسی
۳) سطوح دسترسی: فقط خواندنی (view)، ثبت و ویرایش (edit)، چاپ (print)،
   خروجی اکسل (export)، حذف رکورد (delete)

دو گونه گارد داریم:
- page_*  : برای صفحات HTML — به‌جای خطا، به login/تغییر رمز هدایت می‌کند
- api_*   : برای APIها — خطای 401/403 JSON برمی‌گرداند

طراحی SSO-پسند: همهٔ گاردها فقط به جدول users اتکا دارند؛ در آینده یک
کاربر SSO کافی است در همین جدول ثبت شود (auth_source='sso').
"""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import APP_PREFIX
from .constants import (
    PERM_DENY_MESSAGES,
    PERM_EDIT,
    PERM_DELETE,
    PERM_EXPORT,
    PERM_PRINT,
    PERM_VIEW,
    SECTION_DENY_MESSAGE,
)
from .database import get_db
from .models import User
from .utils.security import SESSION_COOKIE, VIEWAS_COOKIE, read_session_token, read_viewas_token


class PageRedirect(Exception):
    """برای صفحات: به‌جای JSON خطا، مرورگر به آدرس دیگری هدایت می‌شود.

    handler آن در main.py ثبت شده است.
    """

    def __init__(self, url: str):
        self.url = url
        super().__init__(url)


def impersonation_info(request: Request, db: Session) -> tuple[User, User] | None:
    """مشاهده به‌عنوان استان — نسخهٔ 1.20.0.

    اگر کوکی مشاهدهٔ معتبر باشد، (مدیر، کاربر هدف) برمی‌گردد؛ وگرنه None.
    اعتبار کامل: مدیر باید فعال و در سطح «مدیر سامانه» باشد و کاربر هدف هم
    فعال و غیرمدیر. فقط‌خواندنی بودن در middleware اصلی تضمین می‌شود.
    """
    parsed = read_viewas_token(request.cookies.get(VIEWAS_COOKIE))
    if not parsed:
        return None
    admin = db.get(User, parsed["admin_id"])
    target = db.get(User, parsed["target_id"])
    if admin is None or target is None:
        return None
    if not admin.is_active or not admin.is_admin_level:
        return None
    if not target.is_active or target.is_admin_level or target.id == admin.id:
        return None
    return admin, target


def _load_user(request: Request, db: Session) -> User | None:
    uid = read_session_token(request.cookies.get(SESSION_COOKIE))
    if uid is None:
        return None
    user = db.get(User, uid)
    if user is None or not user.is_active:
        return None
    # نسخهٔ 1.20.0 — مشاهده به‌عنوان استان: اگر نشست فعلی مدیر است و کوکی
    # مشاهدهٔ معتبر دارد، کاربرِ هدف (کاربر استان) بازگردانده می‌شود تا همهٔ
    # صفحات و گزارش‌ها دقیقاً با دید همان کاربر رندر شوند؛ فقط‌خواندنی بودن
    # در middleware تضمین می‌شود و رمز کاربر هدف هیچ تغییری نمی‌کند.
    imp = impersonation_info(request, db)
    if imp is not None and user.id == imp[0].id:
        request.state.impersonator_id = imp[0].id
        request.state.impersonator_user = imp[0]
        from .services.roles import attach_role

        attach_role(imp[1], db)
        return imp[1]
    # ردیف نقش از جدول roles (سیستمی/سفارشی) — برای برچسب و دسترسی‌های پیش‌فرض نقش
    from .services.roles import attach_role

    attach_role(user, db)
    return user


def _force_change_check(user: User, request: Request) -> None:
    """کاربری که باید رمزش را عوض کند، فقط اجازهٔ تغییر رمز و خروج دارد.

    در حالت «مشاهده به‌عنوان استان» این الزام نادیده گرفته می‌شود تا پنل
    استان توسط مدیر بدون هیچ تغییری در رمز کاربر قابل بازدید باشد (بند ۶
    سفارش 1.20.0 — پذیرش: کاربر استان بعداً با رمز فعلی خودش وارد شود و
    پیام تغییر اجباری رمز نگیرد).
    """
    if getattr(request.state, "impersonator_id", None):
        return
    path = request.url.path
    allowed = (
        f"{APP_PREFIX}/change-password",
        f"{APP_PREFIX}/logout",
    )
    if user.must_change_password and not path.startswith(allowed):
        raise PageRedirect(f"{APP_PREFIX}/change-password")


# ---------- صفحات ----------

def page_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = _load_user(request, db)
    if user is None:
        raise PageRedirect(f"{APP_PREFIX}/login")
    _force_change_check(user, request)
    return user


def _page_redirect_for_perm(user: User, perm: str) -> str:
    """مقصد امن کاربرِ بدون دسترسی.

    - داشبورد فقط برای کسی که دسترسی دیدن دارد خانهٔ امن است؛ گروه‌های
      استانی (مسئول اجرایی/مدیر کلینیک) که داشبورد ندارند به «آرشیو فرم‌ها»
      می‌روند تا در ریدایرکت بی‌پایان گیر نکنند (نسخهٔ 1.14.0).
    - اگر حتی دسترسی «فقط خواندنی» هم ندارد، به خروج هدایت می‌شود تا
      در یک ریدایرکت بی‌پایان (داشبورد → داشبورد) گیر نکند.
    """
    if perm != PERM_VIEW and user.has_perm(PERM_VIEW):
        if user.can_access_section("dashboard"):
            return f"{APP_PREFIX}/dashboard"
        return f"{APP_PREFIX}/records"
    return f"{APP_PREFIX}/logout"


def page_require_section(key: str):
    """گارد بخش‌های تحلیلی — مسئول اجرایی و مدیر کلینیک اجازهٔ ورود ندارند.

    برای صفحات HTML: به‌جای خطا به «آرشیو فرم‌ها» (یا داشبورد برای بقیه)
    هدایت می‌شود. کلید نامعتبر یعنی بخش بدون محدودیت — باز می‌ماند.
    """

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = page_user(request, db)
        if not user.can_access_section(key):
            # گروه استانی که وارد می‌شود → آرشیو فرم‌ها (خانهٔ امن او)
            raise PageRedirect(f"{APP_PREFIX}/records")
        return user

    return dep


def api_require_section(key: str):
    """گارد API بخش‌های تحلیلی — 403 با پیام فارسی برای گروه‌های استانی."""

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = api_user(request, db)
        if not user.can_access_section(key):
            raise HTTPException(
                status_code=403,
                detail={"message": SECTION_DENY_MESSAGE},
            )
        return user

    return dep


def page_require_perm(perm: str):
    """گارد صفحه بر اساس سطوح دسترسی — مدیر سامانه همیشه مجاز است."""

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = page_user(request, db)
        if not user.has_perm(perm):
            raise PageRedirect(_page_redirect_for_perm(user, perm))
        return user

    return dep


# ---------- APIها ----------

def api_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = _load_user(request, db)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={"message": "ابتدا وارد سامانه شوید.", "login": True},
        )
    if user.must_change_password:
        raise HTTPException(
            status_code=403,
            detail={"message": "ابتدا رمز عبور خود را تغییر دهید.", "change_password": True},
        )
    return user


def api_require_perm(perm: str):
    """گارد API بر اساس سطوح دسترسی — مدیر سامانه همیشه مجاز است."""

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = api_user(request, db)
        if not user.has_perm(perm):
            raise HTTPException(
                status_code=403,
                detail={"message": PERM_DENY_MESSAGES.get(perm, "شما به این عملیات دسترسی ندارید.")},
            )
        return user

    return dep


# ---------- گاردهای سازگار با نسخه‌های قبل (هنوز جایی استفاده می‌شوند) ----------

def page_admin(request: Request, db: Session = Depends(get_db)) -> User:
    """صفحات مدیریتی — فقط سطح «مدیر سامانه»."""
    user = page_user(request, db)
    if not user.is_admin_level:
        raise PageRedirect(_page_redirect_for_perm(user, "admin"))
    return user


def page_staff(request: Request, db: Session = Depends(get_db)) -> User:
    """سازگاری با نسخهٔ قبل: کاربری که اجازهٔ ثبت/ویرایش فرم دارد."""
    user = page_user(request, db)
    if not user.has_perm(PERM_EDIT):
        raise PageRedirect(_page_redirect_for_perm(user, PERM_EDIT))
    return user


def api_admin(request: Request, db: Session = Depends(get_db)) -> User:
    """APIهای مدیریتی — فقط سطح «مدیر سامانه»."""
    user = api_user(request, db)
    if not user.is_admin_level:
        raise HTTPException(
            status_code=403,
            detail={"message": "این عملیات فقط برای مدیر سامانه مجاز است."},
        )
    return user


def api_staff(request: Request, db: Session = Depends(get_db)) -> User:
    """سازگاری با نسخهٔ قبل: کاربری که اجازهٔ ثبت/ویرایش فرم دارد."""
    user = api_user(request, db)
    if not user.has_perm(PERM_EDIT):
        raise HTTPException(
            status_code=403,
            detail={"message": PERM_DENY_MESSAGES[PERM_EDIT]},
        )
    return user


# برای خوانایی کد در روترها
perm_view = api_require_perm(PERM_VIEW)
perm_edit = api_require_perm(PERM_EDIT)
perm_print = api_require_perm(PERM_PRINT)
perm_export = api_require_perm(PERM_EXPORT)
perm_delete = api_require_perm(PERM_DELETE)

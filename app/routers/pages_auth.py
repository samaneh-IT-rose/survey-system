# -*- coding: utf-8 -*-
"""صفحات احراز هویت: ورود، ثبت‌نام، خروج و تغییر رمز عبور — همه زیر /app.

نسخهٔ 1.17.0 — رفع ایرادهای ورود گزارش‌شده:
- نام کاربری با ارقام فارسی/نیم‌فاصله هم پیدا می‌شود (نرمال‌سازی)؛
- رمزی که با چیدمان کیبورد فارسی تایپ شده (مثل rose1234 → قخثس۱۲۳۴)
  به‌صورت خودکار تشخیص داده می‌شود — کاربر PC وارد می‌شود؛
- محدودسازی تلاش ناموفق ورود (سند ممیزی ۳-۴) با پیام روشن و بدون قفل دائمی؛
- کوکی نشست روی HTTPS خودکار «Secure» می‌شود (سند ممیزی ۳-۳)؛
- ثبت‌نام عمومی به‌صورت پیش‌فرض خاموش است (سند ممیزی ۳-۵).
"""
from __future__ import annotations

import re
import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import PageRedirect
from ..config import (
    APP_PREFIX,
    APP_TITLE,
    APP_VERSION,
    BASE_DIR,
    LOGIN_MAX_FAILURES,
    LOGIN_WINDOW_SECONDS,
    ORG_NAME,
    SIGNUP_ENABLED,
)
from ..constants import LEVEL_USER, ROLE_VIEWER
from ..database import get_db
from ..models import User
from ..utils.activity import log_activity
from ..utils.jalali import today_jalali_str
from ..utils.security import (
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    encrypt_secret,
    hash_password,
    make_session_token,
    normalize_username,
    password_variants,
    store_user_password,
    username_candidates,
    verify_password,
)
from ..auth import _load_user
from .pages import _asset_url, _versioned_logo, _versioned_logo_icon

from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))
# مهم: صفحات ورود و تغییر رمز قالب مستقل دارند (base.html را extend نمی‌کنند)؛
# بدون asset() با نسخهٔ ?v=، مرورگر CSS قدیمی کش‌شده را نشان می‌داد و لوگو
# نصفه دیده می‌شد حتی بعد از به‌روزرسانی سرور. اندازهٔ لوگو هم به‌صورت
# استایل درون‌خطی داده شده تا با CSS قدیمیِ کش‌شده هم درست نمایش داده شود.
templates.env.globals["asset"] = _asset_url

router = APIRouter(prefix=APP_PREFIX, tags=["auth"])

MIN_PASSWORD_LEN = 6

# ── محدودسازی تلاش‌های ورود ناموفق (سند ممیزی ۳-۴) ──
# کلید = نام کاربری نرمال‌شده + IP؛ فقط تلاش‌های ناموفق شمرده می‌شوند و
# ورود موفق شمارنده را صفر می‌کند. قفل دائمی وجود ندارد؛ پس از پایان
# پنجرهٔ زمانی کاربر می‌تواند دوباره تلاش کند.
_login_failures: dict[str, list[float]] = {}


def _client_ip(request: Request) -> str:
    # اگر پشت پروکسی معتبر هستیم IP واقعی کلاینت در هدر است
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else ""


def _login_key(username: str, request: Request) -> str:
    return f"{username}|{_client_ip(request)}"


def _login_blocked(username: str, request: Request) -> int:
    """تعداد ثانیهٔ باقی‌ماندهٔ بلوک؛ صفر یعنی مجاز."""
    key = _login_key(username, request)
    now = time.time()
    stamps = [t for t in _login_failures.get(key, []) if now - t < LOGIN_WINDOW_SECONDS]
    _login_failures[key] = stamps
    if len(stamps) >= LOGIN_MAX_FAILURES:
        oldest = stamps[0]
        return max(1, int(LOGIN_WINDOW_SECONDS - (now - oldest)))
    return 0


def _register_login_failure(username: str, request: Request) -> None:
    key = _login_key(username, request)
    now = time.time()
    stamps = [t for t in _login_failures.get(key, []) if now - t < LOGIN_WINDOW_SECONDS]
    stamps.append(now)
    _login_failures[key] = stamps
    # پاک‌سازی کلیدهای قدیمی تا حافظه رشد نکند
    for k in list(_login_failures.keys()):
        if all(now - t >= LOGIN_WINDOW_SECONDS for t in _login_failures[k]):
            del _login_failures[k]


def _clear_login_failures(username: str, request: Request) -> None:
    _login_failures.pop(_login_key(username, request), None)


def _is_https(request: Request) -> bool:
    """درخواست از کانال امن آمده؟ (مستقیم یا پشت پروکسی) — کوکی Secure فقط اینجا"""
    if request.url.scheme == "https":
        return True
    return (request.headers.get("x-forwarded-proto") or "").strip().lower() == "https"


def _auth_ctx(**extra):
    ctx = {
        "app_title": APP_TITLE,
        "org_name": ORG_NAME,
        "logo_url": _versioned_logo(),
        # لوگوی بدون متن برای بلوک برند صفحهٔ ورود/ثبت‌نام/تغییر رمز
        "logo_icon_url": _versioned_logo_icon(),
        "today": today_jalali_str(),
        "prefix": APP_PREFIX,
        "app_version": APP_VERSION,
        # ثبت‌نام عمومی — پیش‌فرض خاموش (نسخهٔ 1.17.0)
        "signup_enabled": SIGNUP_ENABLED,
    }
    ctx.update(extra)
    return ctx


def _set_session_cookie(response: RedirectResponse, user: User, request: Request | None = None) -> None:
    """کوکی نشست — روی HTTPS خودکار Secure (سند ممیزی ۳-۳، نسخهٔ 1.17.0)."""
    secure = bool(request is not None and _is_https(request))
    response.set_cookie(
        SESSION_COOKIE,
        make_session_token(user.id),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
        secure=secure,
    )


@router.get("/login")
def login_page(request: Request, db: Session = Depends(get_db)):
    user = _load_user(request, db)
    if user is not None and user.is_active:
        if user.must_change_password:
            return RedirectResponse(f"{APP_PREFIX}/change-password", status_code=303)
        return RedirectResponse(f"{APP_PREFIX}/", status_code=303)
    return templates.TemplateResponse(request, "login.html", _auth_ctx(page_title="ورود", created=request.query_params.get("created") == "1"))


@router.post("/login")
async def login_do(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    # نسخهٔ 1.17.0: نام کاربری نرمال می‌شود — ارقام فارسی/عربی به لاتین،
    # نیم‌فاصله حذف و حروف بزرگ لاتین کوچک (کاربری که کد ملی را با کیبورد
    # فارسی می‌زند هم حسابش پیدا می‌شود).
    username = normalize_username(str(form.get("username") or ""))
    password = str(form.get("password") or "")

    wait = _login_blocked(username, request)
    if wait:
        minutes = max(1, wait // 60)
        return templates.TemplateResponse(
            request,
            "login.html",
            _auth_ctx(
                page_title="ورود",
                error=f"به‌دلیل تلاش‌های ناموفق زیاد، فعلاً اجازهٔ ورود ندارید؛ حدود {minutes} دقیقه دیگر دوباره تلاش کنید.",
                username=username,
            ),
            status_code=429,
        )

    user = None
    # نسخهٔ 1.20.0 — جست‌وجو با همهٔ گونه‌های منطقی نام کاربری: عین ورودی،
    # بدون صفرهای ابتدایی، و تکمیل به ۱۰ رقم (ریشهٔ ورود‌نشدن بعضی کاربران:
    # صفر ابتدای کد ملی در دیتابیس از بین رفته بود)
    candidates = username_candidates(username)
    if candidates:
        user = db.scalars(select(User).where(User.username.in_(candidates))).first()
    if user is None:
        # شاید کاربر رمز را با ارقام فارسی برای نام کاربری خودش زده باشد
        # (نام کاربری در ورود گروهی = کد ملی) — جست‌وجو با مقدار خام هم
        from ..utils.security import FA_DIGITS

        raw = str(form.get("username") or "").strip()
        alt = raw.translate(FA_DIGITS).strip().lower()
        if alt != username and alt and alt not in candidates:
            user = db.scalars(select(User).where(User.username == alt)).first()

    # آزمایش رمز با همهٔ تفسیرهای منطقی: عین ورودی، ارقام فارسی→لاتین،
    # و برگرداندن چیدمان کیبورد فارسی به لاتین (rose1234 → قخثس۱۲۳۴)
    matched_variant = None
    if user is not None:
        for idx, variant in enumerate(password_variants(password)):
            if verify_password(variant, user.password_hash):
                matched_variant = idx
                break
    if user is None or matched_variant is None:
        _register_login_failure(username, request)
        # هرگز رمز در لاگ ثبت نمی‌شود (سند ممیزی ۳-۲)
        log_activity(db, request, None, "login_failed", f"نام کاربری: {username}", username_override=username)
        error = "نام کاربری یا رمز عبور اشتباه است."
        if user is not None:
            # حساب هست ولی رمز نخورد — راهنمای چیدمان کیبورد (شکایت پرتکرار PC)
            error = "رمز عبور اشتباه است. اگر کیبورد فارسی است آن را EN کنید و دوباره تایپ کنید."
        return templates.TemplateResponse(
            request,
            "login.html",
            _auth_ctx(page_title="ورود", error=error, username=username),
            status_code=401,
        )
    if not user.is_active:
        return templates.TemplateResponse(
            request,
            "login.html",
            _auth_ctx(page_title="ورود", error="حساب کاربری شما غیرفعال است. با مدیر سامانه تماس بگیرید.", username=username),
            status_code=403,
        )

    from datetime import datetime, timezone

    user.last_login_at = datetime.now(timezone.utc)
    # نسخهٔ 1.18.0 — ریشهٔ «نمایش رمز = نامشخص»: کاربرانی که رمزشان را پیش از
    # نسخهٔ 1.17.0 خودشان عوض کرده بودند، نسخهٔ بازیابی‌شدنی نداشتند. با همین
    # ورودِ موفق، رمزی که واقعاً پذیرفته شد به‌صورت رمزشده در password_enc
    # ذخیره می‌شود تا از این پس مدیر بتواند رمز او را ببیند — بدون تغییر هیچ
    # رفتار ورودی و فقط وقتی ستون خالی است (idempotent).
    if matched_variant is not None and not (getattr(user, "password_enc", "") or ""):
        try:
            user.password_enc = encrypt_secret(password_variants(password)[matched_variant])
        except Exception:
            pass  # اگر رمزنگاری نشد، ورود همچنان عادی کار می‌کند
    db.commit()
    _clear_login_failures(username, request)
    if matched_variant > 0:
        # ورود با اصلاح خودکار ارقام/چیدمان کیبورد — فقط برای آمار مدیر، بدون رمز
        log_activity(
            db, request, user, "login_success",
            "ورود موفق (رمز با اصلاح خودکار چیدمان کیبورد/ارقام پذیرفته شد)",
        )
    else:
        log_activity(db, request, user, "login_success")

    target = f"{APP_PREFIX}/change-password" if user.must_change_password else f"{APP_PREFIX}/"
    response = RedirectResponse(target, status_code=303)
    _set_session_cookie(response, user, request)
    return response


@router.get("/signup")
def signup_page(request: Request, db: Session = Depends(get_db)):
    """صفحهٔ ثبت‌نام — نسخهٔ 1.17.0: پیش‌فرض خاموش (سند ممیزی ۳-۵).

    این سامانه داخلی است؛ حساب کاربران را مدیر سامانه از صفحهٔ «کاربران»
    یا ورود گروهی اکسل می‌سازد. برای بازکردن ثبت‌نام عمومی متغیر محیطی
    SURVEY_ALLOW_SIGNUP=1 لازم است.
    """
    user = _load_user(request, db)
    if user is not None and user.is_active:
        return RedirectResponse(f"{APP_PREFIX}/", status_code=303)
    if not SIGNUP_ENABLED:
        return templates.TemplateResponse(
            request,
            "signup.html",
            _auth_ctx(
                page_title="ثبت‌نام",
                error="ثبت‌نام عمومی غیرفعال است؛ حساب کاربری را مدیر سامانه می‌سازد. با مدیر سامانه تماس بگیرید.",
                form={},
            ),
            status_code=403,
        )
    return templates.TemplateResponse(
        request,
        "signup.html",
        _auth_ctx(page_title="ثبت‌نام", error=None, form={}),
    )


@router.post("/signup")
async def signup_do(request: Request, db: Session = Depends(get_db)):
    """ساخت حساب با نام کاربری شخصی — فقط وقتی ثبت‌نام عمومی باز باشد."""
    user = _load_user(request, db)
    if user is not None and user.is_active:
        return RedirectResponse(f"{APP_PREFIX}/", status_code=303)
    if not SIGNUP_ENABLED:
        return templates.TemplateResponse(
            request,
            "signup.html",
            _auth_ctx(
                page_title="ثبت‌نام",
                error="ثبت‌نام عمومی غیرفعال است؛ حساب کاربری را مدیر سامانه می‌سازد.",
                form={},
            ),
            status_code=403,
        )

    form = await request.form()
    full_name = str(form.get("full_name") or "").strip()
    username = str(form.get("username") or "").strip().lower()
    p1 = str(form.get("password") or "")
    p2 = str(form.get("password2") or "")

    error = None
    if len(full_name) < 2 or len(full_name) > 120:
        error = "نام و نام خانوادگی را وارد کنید (حداقل ۲ نویسه)."
    elif not re.fullmatch(r"[a-z0-9._-]{3,30}", username):
        error = "نام کاربری باید ۳ تا ۳۰ نویسه و فقط حروف انگلیسی، عدد، نقطه، خط تیره یا زیرخط باشد."
    elif len(p1) < MIN_PASSWORD_LEN:
        error = f"رمز عبور باید حداقل {MIN_PASSWORD_LEN} نویسه باشد."
    elif p1 != p2:
        error = "تکرار رمز عبور با رمز عبور یکسان نیست."
    else:
        exists = db.scalars(select(User).where(User.username == username)).first()
        if exists is not None:
            error = "این نام کاربری قبلاً ثبت شده است؛ نام دیگری انتخاب کنید."

    if error:
        log_activity(db, request, None, "signup_failed", f"خطا: {error} — نام کاربری: {username}", username_override=username)
        return templates.TemplateResponse(
            request,
            "signup.html",
            _auth_ctx(page_title="ثبت‌نام", error=error, form={"full_name": full_name, "username": username}),
            status_code=422,
        )

    new_user = User(
        username=username,
        full_name=full_name,
        role=ROLE_VIEWER,
        level=LEVEL_USER,
        is_active=True,
        must_change_password=False,
    )
    store_user_password(new_user, p1)
    db.add(new_user)
    db.commit()
    log_activity(
        db, request, None, "user_signup",
        f"ثبت‌نام خودکار کاربر «{full_name}» — نقش پیش‌فرض: مشاهده‌گر",
        username_override=username,
    )

    return RedirectResponse(f"{APP_PREFIX}/login?created=1", status_code=303)


@router.get("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    user = _load_user(request, db)
    if user is not None:
        log_activity(db, request, user, "logout")
    response = RedirectResponse(f"{APP_PREFIX}/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


def change_password_page(request: Request, db: Session = Depends(get_db)):
    user = _load_user(request, db)
    if user is None:
        raise PageRedirect(f"{APP_PREFIX}/login")
    return templates.TemplateResponse(
        request,
        "change_password.html",
        _auth_ctx(page_title="تغییر رمز عبور", forced=bool(user.must_change_password), error=None),
    )


async def change_password_do(request: Request, db: Session = Depends(get_db)):
    user = _load_user(request, db)
    if user is None:
        raise PageRedirect(f"{APP_PREFIX}/login")

    form = await request.form()
    current = str(form.get("current_password") or "")
    new1 = str(form.get("new_password") or "")
    new2 = str(form.get("new_password2") or "")

    error = None
    if not verify_password(current, user.password_hash):
        error = "رمز عبور فعلی اشتباه است."
    elif len(new1) < MIN_PASSWORD_LEN:
        error = f"رمز جدید باید حداقل {MIN_PASSWORD_LEN} نویسه باشد."
    elif new1 != new2:
        error = "تکرار رمز جدید با رمز جدید یکسان نیست."
    elif new1 == current:
        error = "رمز جدید نباید با رمز فعلی یکسان باشد."

    if error:
        return templates.TemplateResponse(
            request,
            "change_password.html",
            _auth_ctx(page_title="تغییر رمز عبور", forced=bool(user.must_change_password), error=error),
            status_code=422,
        )

    store_user_password(user, new1)
    was_forced = bool(user.must_change_password)
    user.must_change_password = False
    db.commit()
    log_activity(db, request, user, "password_changed_forced" if was_forced else "password_changed", "تغییر رمز توسط خود کاربر")

    response = RedirectResponse(f"{APP_PREFIX}/", status_code=303)
    _set_session_cookie(response, user, request)  # تازه‌سازی سشن پس از تغییر
    return response


# ثبت مسیرها با متدهای مشخص
router.add_api_route("/change-password", change_password_page, methods=["GET"], include_in_schema=False)
router.add_api_route("/change-password", change_password_do, methods=["POST"], include_in_schema=False)

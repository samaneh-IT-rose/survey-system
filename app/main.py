# -*- coding: utf-8 -*-
"""نقطه ورود FastAPI — سامانه نظرسنجی‌ها."""
import logging
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import APP_PREFIX, APP_TITLE, BASE_DIR
from .database import Base, SessionLocal, engine
from .routers import (
    api_dashboard,
    api_extract,
    api_export,
    api_form_access,
    api_keys,
    api_locations,
    api_logs,
    api_roles,
    api_surveys,
    api_template,
    api_users,
    api_v1,
    api_criticisms,
    pages,
    pages_auth,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    # مهاجرت‌های خودکار سبک: ستون‌های فیلدهای فرم نمونه + سطح کاربری و
    # سطوح دسترسی کاربران + ستون‌های چند-فرمی — بدون دست‌زدن به داده‌های موجود
    from .database import ensure_schema_updates, tag_legacy_rows

    ensure_schema_updates(engine)
    tag_legacy_rows(engine)
    with SessionLocal() as _db:
        # اطمینان از وجود الگوی رسمی همهٔ فرم‌ها (سؤال‌ها و وضعیت‌های تماس هر فرم)
        from .services.form_template import ensure_form_templates
        # ادغام استان‌ها/شهرستان‌های فایل اکسل رسمی با دیتابیس (نسخهٔ 1.9.0)
        from .services.geo import ensure_official_locations, heal_user_province_names

        geo = ensure_official_locations(_db)
        if geo["provinces_added"] or geo["counties_added"]:
            logging.getLogger("survey.geo").warning(
                "ensure_official_locations: +%s province(s), +%s county(es)",
                geo["provinces_added"], geo["counties_added"],
            )
        # نسخهٔ 1.17.0: اصلاح نام استان کاربران موجود (مثل «کهگیلویه و بویر احمد»
        # اکسل به نام رسمی) — علت اصلی بسته‌شدن لیست شهرستان‌ها و ثبت نشدن فرم‌ها
        healed = heal_user_province_names(_db)
        if healed["users_fixed"]:
            logging.getLogger("survey.geo").warning(
                "heal_user_province_names: %s user(s) matched to official province names",
                healed["users_fixed"],
            )
        # نسخهٔ 1.20.0 — پر کردن شناسهٔ ثابت استان کاربران (users.province_id)
        # تخصیص/فیلتر فرم‌ها با شناسهٔ ثابت، نه متن نام (سفارش کارفرما؛
        # ریشهٔ مشکل فرم‌های سیستان و بلوچستان)
        from .services.geo import fill_user_province_ids, heal_usernames

        pfilled = fill_user_province_ids(_db)
        if pfilled["users_filled"]:
            logging.getLogger("survey.geo").warning(
                "fill_user_province_ids: %s user(s) got a fixed province id",
                pfilled["users_filled"],
            )
        # نسخهٔ 1.20.0 — اصلاح نام کاربری‌های عددیِ بدون صفر ابتدایی
        # (ریشهٔ ورود‌نشدن بعضی کاربران با کد ملی درست)
        ufixed = heal_usernames(_db)
        if ufixed["usernames_fixed"]:
            logging.getLogger("survey.users").warning(
                "heal_usernames: %s username(s) zero-padded to 10 digits",
                ufixed["usernames_fixed"],
            )
        # نسخهٔ 1.20.0 — صدور کد پیگیری برای پاسخ‌های قبلی (بدون تغییر محتوا؛ idempotent)
        from .services.tracking import backfill_tracking_codes

        backfilled_codes = backfill_tracking_codes(_db)
        if backfilled_codes:
            logging.getLogger("survey.tracking").warning(
                "backfill_tracking_codes: %s survey row(s) got a tracking code",
                backfilled_codes,
            )
        # نسخهٔ 1.17.0: پرکردن نسخهٔ بازیابی‌شدنی رمز کاربرانی که رمزشان هنوز
        # یکی از رمزهای اولیهٔ شناخته‌شده است (تا «نمایش رمز توسط مدیر» از همان
        # ابتدا کار کند؛ کاربرانی که رمزشان را عوض کرده‌اند دست‌نخورده می‌مانند)
        from .services.password_recovery import backfill_recoverable_passwords

        backfilled = backfill_recoverable_passwords(_db)
        if backfilled:
            logging.getLogger("survey.users").warning(
                "backfill_recoverable_passwords: %s user(s)", backfilled
            )
        # قواعد پیش‌فرض دو لایهٔ دسترسی فرم‌ها (نسخهٔ 1.9.0)
        from .services.form_access import ensure_form_access_rules

        ensure_form_access_rules(_db)
        ensure_form_templates(_db)
        # گزینه‌های فرم مورد حاد در جدول (قابل ویرایش از مدیریت الگو — 1.14.0)
        from .services.acute import ensure_acute_options

        ensure_acute_options(_db)
        # متون و برچسب‌های قابل ویرایش هر فرم (مدیریت الگو — 1.15.0)
        from .services.form_texts import ensure_form_texts

        ensure_form_texts(_db)
        # نقش‌های سیستمی + سازگاری نقش‌های سفارشی (نسخهٔ 1.6.0)
        from .services.roles import ensure_roles

        ensure_roles(_db)
        # ثبت نسخهٔ schema در جدول schema_version — سند ممیزی ۳-۶ (نسخهٔ 1.19.0)
        from .database import record_schema_version

        recorded = record_schema_version()
        logging.getLogger("survey.migrate").info("schema version recorded: %s", recorded)
    _bootstrap_admin()
    yield


def _bootstrap_admin() -> None:
    """اگر هیچ کاربری نباشد، حساب مدیر اولیه ساخته می‌شود — نسخهٔ 1.17.0.

    اصلاح یافتهٔ بحرانی سند ممیزی (۳-۲): رمز اولیه دیگر در کد ثابت نیست و
    هرگز در لاگ یا ActivityLog نوشته نمی‌شود:
    - اگر متغیر محیطی SURVEY_ADMIN_PASSWORD تنظیم شده باشد همان استفاده می‌شود؛
    - وگرنه رمز تصادفی یک‌بارمصرف ساخته و در فایل data/admin_initial_password.txt
      ذخیره می‌شود؛ لاگ فقط مسیر فایل را نشان می‌دهد.
    کاربر در اولین ورود مجبور به تغییر رمز است.
    """
    import os
    import secrets as _secrets
    from sqlalchemy import func, select

    from .constants import LEVEL_ADMIN, ROLE_ADMIN
    from .models import User
    from .utils.security import store_user_password

    with SessionLocal() as db:
        count = db.scalar(select(func.count()).select_from(User)) or 0
        if count > 0:
            return
        env_password = os.environ.get("SURVEY_ADMIN_PASSWORD", "").strip()
        if env_password:
            initial_password = env_password
            hint = "متغیر محیطی SURVEY_ADMIN_PASSWORD"
        else:
            initial_password = _secrets.token_urlsafe(9)  # ~۱۲ نویسه
            # ذخیرهٔ امن یک‌بارمصرف روی دیسک — تنها راه تحویل رمز به مدیر
            hint = "فایل data/admin_initial_password.txt"
            try:
                data_dir = BASE_DIR / "data"
                data_dir.mkdir(parents=True, exist_ok=True)
                pw_file = data_dir / "admin_initial_password.txt"
                pw_file.write_text(initial_password, encoding="utf-8")
                try:
                    os.chmod(pw_file, 0o600)  # در ویندوز نادیده گرفته می‌شود — بی‌ضرر
                except OSError:
                    pass
            except OSError:
                hint = "نام کاربری admin — رمز از متغیر محیطی SURVEY_ADMIN_PASSWORD"

        admin = User(
            username="admin",
            full_name="مدیر سامانه",
            role=ROLE_ADMIN,
            level=LEVEL_ADMIN,
            is_active=True,
            must_change_password=True,
        )
        store_user_password(admin, initial_password)
        db.add(admin)
        db.commit()

        from .models import ActivityLog

        db.add(
            ActivityLog(
                username="system",
                action="system_bootstrap",
                detail=f"حساب مدیر اولیه (admin) ساخته شد — رمز اولیه در {hint}",
            )
        )
        db.commit()
        logging.getLogger("survey.bootstrap").warning(
            "Bootstrap admin created: username=admin, initial password stored at %s (must change on first login)",
            hint,
        )


app = FastAPI(title=APP_TITLE, lifespan=lifespan, docs_url="/docs", openapi_url="/openapi.json")

static_dir = BASE_DIR / "app" / "static"
app.mount("/app/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/", include_in_schema=False)
def root_redirect():
    """آدرس کوتاه بدون پسوند — http://<IP>:8090/ — به صفحهٔ اصلی هدایت می‌شود.

    قبلاً چنین مسیری وجود نداشت و کاربری که فقط نشانی سرور را می‌زد
    (بدون /app/) خطای 404 می‌گرفت و به این نتیجه می‌رسید که «برنامه
    جایی غیر از سرور اجرا نمی‌شود».
    """
    return RedirectResponse(url=APP_PREFIX + "/", status_code=307)


@app.middleware("http")
async def no_cache_html(request: Request, call_next):
    """صفحات HTML هرگز کش نشوند — مرورگر همیشه نسخهٔ تازه را می‌گیرد.

    بدون این، مرورگر می‌تواند HTML قدیمی (بدون ?v= فایل‌های استاتیک) را
    هفته‌ها نشان دهد و کاربر بعد از هر آپدیت ظاهر قدیمی ببیند.
    """
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.middleware("http")
async def same_origin_guard(request: Request, call_next):
    """کنترل سبک CSRF (نسخهٔ 1.17.0 — سند ممیزی بخش CSRF):

    درخواست‌های تغییردهندهٔ POST/PATCH/PUT/DELETE که هدر Origin دارند،
    فقط از همان میزبان خودِ سامانه پذیرفته می‌شوند. درخواست‌های بی‌Origin
    (کلاینت‌های وب‌سرویس با X-API-Key، curl و ابزارها) بدون تغییر رد می‌شوند.
    کوکی نشست SameSite=Lax است و این لایهٔ دوم دفاع است.
    """
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        origin = (request.headers.get("origin") or "").strip()
        if origin and not request.headers.get("x-api-key"):
            try:
                from urllib.parse import urlparse

                o = urlparse(origin)
                if o.netloc and o.netloc != request.headers.get("host", ""):
                    return JSONResponse(
                        status_code=403,
                        content={"detail": {"message": "درخواست از دامنهٔ دیگر پذیرفته نمی‌شود."}},
                    )
            except ValueError:
                pass
    return await call_next(request)


@app.middleware("http")
async def viewas_readonly_guard(request: Request, call_next):
    """فقط‌خواندنی بودن «مشاهده به‌عنوان استان» — نسخهٔ 1.20.0 (بند ۶ سفارش).

    در حالت مشاهده، همهٔ درخواست‌های تغییردهندهٔ POST/PATCH/PUT/DELETE —
    به‌جز پایان مشاهده، ورود/خروج و فایل‌های استاتیک — با ۴۰۳ رد می‌شوند تا
    مدیر در پنل استان هیچ داده‌ای را تغییر ندهد.
    """
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        from .utils.security import VIEWAS_COOKIE, read_viewas_token

        parsed = read_viewas_token(request.cookies.get(VIEWAS_COOKIE))
        if parsed:
            path = request.url.path
            allowed_prefixes = (
                f"{APP_PREFIX}/viewas/",
                f"{APP_PREFIX}/logout",
                f"{APP_PREFIX}/login",
                f"{APP_PREFIX}/static/",
                "/app/static/",
            )
            if not path.startswith(allowed_prefixes):
                return JSONResponse(
                    status_code=403,
                    content={"detail": {"message": "در حالت «مشاهده به‌عنوان استان» فقط اجازهٔ دیدن دارید؛ برای ثبت یا ویرایش، مشاهده را پایان دهید."}},
                )
    return await call_next(request)


app.include_router(pages.router)
app.include_router(pages_auth.router)
app.include_router(api_locations.router, prefix=APP_PREFIX)
app.include_router(api_template.router, prefix=APP_PREFIX)
app.include_router(api_surveys.router, prefix=APP_PREFIX)
app.include_router(api_extract.router, prefix=APP_PREFIX)
app.include_router(api_export.router, prefix=APP_PREFIX)
app.include_router(api_dashboard.router, prefix=APP_PREFIX)
app.include_router(api_users.router, prefix=APP_PREFIX)
app.include_router(api_roles.router, prefix=APP_PREFIX)
app.include_router(api_form_access.router, prefix=APP_PREFIX)
app.include_router(api_criticisms.router, prefix=APP_PREFIX)
app.include_router(api_logs.router, prefix=APP_PREFIX)
app.include_router(api_keys.router, prefix=APP_PREFIX)
app.include_router(api_v1.router, prefix=APP_PREFIX)


from .auth import PageRedirect  # noqa: E402 — بعد از ساخت app لازم نیست بالا باشد


@app.exception_handler(PageRedirect)
async def page_redirect_handler(request: Request, exc: PageRedirect):
    """برای صفحات HTML هدایت تمیز انجام می‌دهد (به‌جای خطای JSON)."""
    return RedirectResponse(exc.url, status_code=303)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # ثبت کامل ردپای خطا در لاگ سرور (logs/server.log) برای امکان عیب‌یابی
    logging.getLogger("survey.error").error(
        "Unhandled error on %s %s\n%s",
        request.method,
        request.url.path,
        traceback.format_exc(),
    )
    # پیام خطای استاندارد بدون افشای جزئیات سرور (بخش ۱۴ و ۱۵ سند)
    return JSONResponse(
        status_code=500,
        content={"detail": {"message": "خطای غیرمنتظره در سرور رخ داد. لطفاً دوباره تلاش کنید."}},
    )


@app.get("/healthz", include_in_schema=False)
def healthz():
    """سلامت سرویس — نسخهٔ 1.17.0: اتصال دیتابیس هم کنترل می‌شود.

    شکل پاسخ برای اسکریپت به‌روزرسانی (نسخه در healthz) حفظ شده است؛
    فقط وقتی دیتابیس پاسخ نمی‌دهد وضعیت degraded با کد ۵۰۳ برمی‌گردد.
    """
    from .config import APP_VERSION
    from .database import current_schema_version, engine
    from sqlalchemy import text

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:
        db_status = "error"

    body = {
        "status": "ok" if db_status == "ok" else "degraded",
        "version": APP_VERSION,
        "database": db_status,
        # نسخهٔ schema دیتابیس — سند ممیزی ۳-۶ (نسخهٔ 1.19.0)
        "schema": current_schema_version(),
    }
    if db_status != "ok":
        return JSONResponse(status_code=503, content=body)
    return body

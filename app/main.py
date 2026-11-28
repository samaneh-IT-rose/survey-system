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
    # اطمینان از وجود الگوی رسمی همهٔ فرم‌ها (سؤال‌ها و وضعیت‌های تماس هر فرم)
    from .services.form_template import ensure_form_templates

    with SessionLocal() as _db:
        # ادغام استان‌ها/شهرستان‌های فایل اکسل رسمی با دیتابیس (نسخهٔ 1.9.0)
        from .services.geo import ensure_official_locations

        geo = ensure_official_locations(_db)
        if geo["provinces_added"] or geo["counties_added"]:
            logging.getLogger("survey.geo").warning(
                "ensure_official_locations: +%s province(s), +%s county(es)",
                geo["provinces_added"], geo["counties_added"],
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
    _bootstrap_admin()
    yield


def _bootstrap_admin() -> None:
    """اگر هیچ کاربری نباشد، حساب مدیر اولیه ساخته می‌شود.

    نام کاربری: admin — رمز اولیه: admin123 — کاربر در اولین ورود
    مجبور به تغییر رمز می‌شود (بخش امنیت سند).
    """
    from sqlalchemy import func, select

    from .constants import LEVEL_ADMIN, ROLE_ADMIN
    from .models import User
    from .utils.security import hash_password

    with SessionLocal() as db:
        count = db.scalar(select(func.count()).select_from(User)) or 0
        if count > 0:
            return
        admin = User(
            username="admin",
            password_hash=hash_password("admin123"),
            full_name="مدیر سامانه",
            role=ROLE_ADMIN,
            level=LEVEL_ADMIN,
            is_active=True,
            must_change_password=True,
        )
        db.add(admin)
        db.commit()

        from .models import ActivityLog

        db.add(
            ActivityLog(
                username="system",
                action="system_bootstrap",
                detail="حساب مدیر اولیه (admin) ساخته شد — رمز موقت admin123",
            )
        )
        db.commit()
        logging.getLogger("survey.bootstrap").warning(
            "Bootstrap admin created: username=admin password=admin123 (must change on first login)"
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
    from .config import APP_VERSION
    return {"status": "ok", "version": APP_VERSION}

# -*- coding: utf-8 -*-
"""صفحات رابط کاربری (Jinja2) — همه زیر پیشوند /app و با کنترل دسترسی."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import PageRedirect, impersonation_info, page_admin, page_require_perm, page_require_section, page_user
from ..config import APP_PREFIX, APP_TITLE, BASE_DIR, LOGO_URL, ORG_NAME
from ..constants import PERM_EDIT, PERM_PRINT, PERM_VIEW
from ..database import get_db
from ..forms_registry import all_forms, enabled_forms
from ..models import Survey, User
from ..utils.activity import log_activity
from ..utils.jalali import gregorian_to_jalali, is_jalali_leap, today_jalali_str
from ..utils.security import (
    SESSION_COOKIE,
    VIEWAS_COOKIE,
    VIEWAS_TTL_SECONDS,
    make_viewas_token,
    read_session_token,
)

def _viewas_context(request: Request):
    """وضعیت «مشاهده به‌عنوان استان» برای نوار هشدار بالای همهٔ صفحه‌ها (1.20.0)."""
    active = bool(getattr(request.state, "impersonator_id", None))
    return {"viewas_active": active}


templates = Jinja2Templates(
    directory=str(BASE_DIR / "app" / "templates"),
    context_processors=[_viewas_context],
)


def _asset_url(path: str) -> str:
    """نشانی فایل استاتیک با نسخهٔ مبتنی بر زمان تغییر فایل.

    بدون این پارامتر، مرورگر پس از هر به‌روزرسانی CSS/JS همچنان نسخهٔ قدیمی
    کش‌شده را نشان می‌دهد (مثل مشکل بریده‌شدن کادر سال تاریخ).
    """
    f = BASE_DIR / "app" / path
    try:
        v = int(f.stat().st_mtime)
    except OSError:
        v = 0
    return f"{APP_PREFIX}/{path}?v={v}"


def _versioned_logo() -> str:
    """نشانی لوگو با پارامتر نسخه — اگر لوگو عوض شود مرورگر نسخهٔ جدید را می‌گیرد."""
    url = LOGO_URL
    if url.startswith(f"{APP_PREFIX}/static/"):
        url = _asset_url(url[len(f"{APP_PREFIX}/"):])
    return url


# لوگوی بدون متن («راه زندگی» در فایل اصلی حذف شده) — فقط برای صفحهٔ ورود/ثبت‌نام؛
# سربرگ چاپ همان logo.png کامل را نشان می‌دهد تا با فایل نمونه یکی بماند.
LOGO_ICON_URL = "/app/static/logo/logo-icon.png"


def _versioned_logo_icon() -> str:
    """نشانی لوگوی بدون متن برای صفحهٔ ورود — اگر فایل نبود، لوگوی کامل."""
    f = BASE_DIR / "app" / "static" / "logo" / "logo-icon.png"
    if not f.exists():
        return _versioned_logo()
    return _asset_url("static/logo/logo-icon.png")


templates.env.globals["asset"] = _asset_url

router = APIRouter(prefix=APP_PREFIX, tags=["pages"])


def _ctx(user: User | None = None, db: Session | None = None, **extra):
    from ..services.scope import user_forms

    # فرم‌های قابل نمایش کاربر — با قواعد لایهٔ سازمانی (سطح استان / ادارهٔ استان)
    if db is not None:
        visible_forms = user_forms(user, db)
    else:
        from ..database import SessionLocal

        with SessionLocal() as _s:
            visible_forms = user_forms(user, _s)

    ctx = {
        "app_title": APP_TITLE,
        "org_name": ORG_NAME,
        "logo_url": _versioned_logo(),
        "today": today_jalali_str(),
        "prefix": APP_PREFIX,
        "asset": _asset_url,
        "user": user,
        # منوی «فرم‌ها» — فقط فرم‌هایی که این کاربر اجازهٔ دیدنشان را دارد
        "forms": visible_forms,
    }
    # منوی «فرم‌ها» با دو بخش (نسخهٔ 1.15.0): فرم با واژهٔ «حاد» در عنوان
    # → بخش «پیگیری»؛ بقیه → بخش «نظرسنجی».
    ctx["survey_forms"] = [f for f in visible_forms if "حاد" not in (f.get("title") or "")]
    ctx["followup_forms"] = [f for f in visible_forms if "حاد" in (f.get("title") or "")]
    ctx.update(extra)
    return ctx


def _year_range() -> list[int]:
    jy_now = int(today_jalali_str()[:4])
    return list(range(jy_now - 10, jy_now + 3))


def _form_error(request: Request, user: User, status: int, error_title: str, error_message: str, error_hint: str = ""):
    """صفحهٔ خطای دوستانه به‌جای پیام خام JSON — نسخهٔ 1.21.0.

    کاربرِ لاگین‌شده وقتی فرمی را باز می‌کند که برای حسابش باز نیست
    (مثلاً لینک باقیمانده در سربرگ قبلی یا نشانی مستقیم)، به‌جای
    {"detail":"به این نوع فرم دسترسی ندارید."} یک صفحهٔ HTML با توضیح
    دقیق و راهنمای رفع می‌بیند.
    """
    return templates.TemplateResponse(
        request,
        "form_error.html",
        _ctx(
            user,
            page_title="دسترسی به فرم",
            error_title=error_title,
            error_message=error_message,
            error_hint=error_hint,
        ),
        status_code=status,
    )


@router.get("/", response_class=HTMLResponse)
def form_root(request: Request, user: User = Depends(page_require_perm(PERM_EDIT))):
    """مسیر قدیمی فرم — پرت به اولین فرم فعال (منوی «فرم‌های نظرسنجی»)."""
    from ..forms_registry import DEFAULT_FORM_KEY

    return RedirectResponse(url=f"{APP_PREFIX}/form/{DEFAULT_FORM_KEY}", status_code=307)


@router.get("/form/{form_key}", response_class=HTMLResponse)
def form_page(form_key: str, request: Request, user: User = Depends(page_require_perm(PERM_EDIT)), db: Session = Depends(get_db)):
    """صفحهٔ ثبت هر فرم — سؤال‌ها و وضعیت‌های تماس همان فرم.

    فرم موردی (مثل «مورد حاد حضوری») ساختار رضایت‌سنجی ندارد و با
    قالب اختصاصی form_acute.html رندر می‌شود (نسخهٔ 1.11.0).
    """
    from ..forms_registry import form_by_key
    from ..models import ContactOption, Question
    from ..services.form_template import contacts_for_form, questions_for_form

    form = form_by_key(form_key)
    if form is None:
        # نسخهٔ 1.21.0: به‌جای پیام خام JSON، صفحهٔ توضیحی دوستانه
        return _form_error(
            request, user, 404,
            "چنین فرمی در سامانه ثبت نشده است",
            f"نشانی «{form_key}» به هیچ‌یک از فرم‌های سامانه مربوط نمی‌شود؛ ممکن است لینک قدیمی یا ناقص باشد.",
            "اگر نشانی را دستی وارد کرده‌اید آن را بازبینی کنید یا از منوی «فرم‌ها» فرم موردنظر را انتخاب کنید.",
        )
    # قواعد لایهٔ سازمانی (سطح استان / ادارهٔ استان) + «فرم‌های مجاز» کاربر —
    # اگر هیچ‌کدام این فرم را باز نکرده باشد، صفحهٔ ثبت باز نمی‌شود (نسخهٔ 1.9.0)
    from ..services.scope import can_access_form

    if not can_access_form(user, form["key"], db):
        # نسخهٔ 1.21.0: پیام خام JSON حذف شد — توضیح دقیق + راهنمای رفع
        return _form_error(
            request, user, 403,
            "این فرم برای حساب کاربری شما باز نشده است",
            "مدیر سامانه برای هر کاربر مشخص می‌کند کدام فرم‌ها را ببیند و ثبت کند؛ «فرم "
            + form["title"] + "» در فهرست مجاز حساب شما نیست.",
            "اگر ثبت این فرم بخشی از برنامهٔ کاری شما است، از مدیر سامانه بخواهید در صفحهٔ «کاربران» بخش «فرم‌های مجاز» آن را برایتان تیک بزند.",
        )

    if form.get("kind") == "workshop":
        from ..services.form_texts import effective_form
        from ..services.workshop import INFO_SOURCE_OPTIONS

        questions = questions_for_form(db, form["key"])
        return templates.TemplateResponse(
            request,
            "form_workshop.html",
            _ctx(
                user,
                page_title=form["title"],
                form=effective_form(db, form),
                questions=[{"id": q.id, "text": q.text} for q in questions],
                info_options=INFO_SOURCE_OPTIONS,
                years=_year_range(),
                leap_years=[y for y in _year_range() if is_jalali_leap(y)],
            ),
        )

    if form.get("kind") == "case":
        from ..services.acute import acute_options_for
        from ..services.form_texts import acute_labels, effective_form

        return templates.TemplateResponse(
            request,
            "form_acute.html",
            _ctx(
                user,
                page_title=form["title"],
                # برچسب‌های قابل ویرایش فرم (مدیریت الگو) در دیکشنری فرم ادغام می‌شود — 1.15.0
                form=effective_form(db, form),
                # فهرست‌ها از جدول (قابل ویرایش از مدیریت الگو) — نسخهٔ 1.14.0
                risk_types=acute_options_for(db, "risk"),
                referral_types=acute_options_for(db, "referral"),
                # نسخهٔ 1.15.0: سطوح شدت و فوریت هم از جدول می‌آید
                severity_levels=acute_options_for(db, "severity"),
                # برچسب فیلدهای متنی فرم حاد — از مدیریت الگو (1.15.0)
                acute_labels=acute_labels(db),
                years=_year_range(),
                leap_years=[y for y in _year_range() if is_jalali_leap(y)],
            ),
        )

    from ..services.form_texts import effective_form

    questions = questions_for_form(db, form["key"])
    contacts = contacts_for_form(db, form["key"])
    return templates.TemplateResponse(
        request,
        "form.html",
        _ctx(
            user,
            page_title=form["title"],
            # برچسب‌های قابل ویرایش فرم (مدیریت الگو) در دیکشنری فرم ادغام می‌شود — 1.15.0
            form=effective_form(db, form),
            questions=[{"id": q.id, "text": q.text} for q in questions],
            contact_options=[
                {"id": c.id, "text": c.text, "requires_answers": c.requires_answers}
                for c in contacts
            ],
            years=_year_range(),
            leap_years=[y for y in _year_range() if is_jalali_leap(y)],
        ),
    )


@router.get("/records", response_class=HTMLResponse)
def records_page(request: Request, user: User = Depends(page_require_perm(PERM_VIEW))):
    return templates.TemplateResponse(request, "records.html", _ctx(user, page_title="آرشیو فرم‌ها"))


@router.get("/extract", response_class=HTMLResponse)
def extract_page(
    request: Request,
    user: User = Depends(page_require_section("extract")),
    db: Session = Depends(get_db),
):
    """استخراج آزاد داده از تمام فرم‌ها — انتخاب فرم و هر ستون دلخواه (نسخهٔ 1.7.0).

    ساختار ستون‌ها از extract_schema می‌آید؛ فرم مورد حاد فیلدهای اختصاصی
    خودش را با توکن «a:…» نشان می‌دهد (نسخهٔ 1.11.0).
    گروه‌های استانی (مسئول اجرایی/مدیر کلینیک) به این بخش راه ندارند (1.14.0).
    """
    from ..services.extract import extract_schema
    from ..services.scope import user_forms

    schema = extract_schema(db, user)
    forms = user_forms(user, db)
    return templates.TemplateResponse(
        request,
        "extract.html",
        _ctx(
            user,
            page_title="استخراج داده از فرم‌ها",
            base_fields=schema["base_fields"],
            form_questions={f["key"]: f["questions"] for f in schema["forms"]},
            forms=forms,
        ),
    )


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request, user: User = Depends(page_require_section("dashboard"))):
    """داشبورد آماری — گروه‌های استانی راه ندارند (نسخهٔ 1.14.0)."""
    return templates.TemplateResponse(request, "dashboard.html", _ctx(user, page_title="داشبورد آماری"))


@router.get("/template", response_class=HTMLResponse)
def template_page(request: Request, user: User = Depends(page_admin)):
    """مدیریت الگوی فرم — همهٔ فرم‌ها (نسخهٔ 1.14.0).

    فرم‌های رضایت‌سنجی: سؤال‌ها و وضعیت‌های تماس. فرم موردی (مورد حاد
    حضوری): فهرست «نوع خطر» و «نوع ارجاع» — همه از همین صفحه قابل
    ویرایش/افزودن/حذف‌اند.
    """
    # نسخهٔ 1.15.1 — همهٔ فرم‌ها حتی غیرفعال‌ها (مثل فرم تلفنی قدیمی tel) در
    # dropdown مدیریت الگو هستند تا «ویرایش سؤال‌های همهٔ فرم‌ها» کامل باشد.
    forms = all_forms()
    return templates.TemplateResponse(request, "template_admin.html", _ctx(user, page_title="مدیریت الگوی فرم", forms=forms))


@router.get("/form-access", response_class=HTMLResponse)
def form_access_page(request: Request, user: User = Depends(page_admin)):
    """سطح دسترسی فرم‌ها — قواعد دو لایهٔ «سطح استان» و «ادارهٔ استان» (نسخهٔ 1.9.0)."""
    return templates.TemplateResponse(request, "form_access.html", _ctx(user, page_title="سطح دسترسی فرم‌ها"))


@router.get("/criticisms", response_class=HTMLResponse)
def criticisms_page(request: Request, user: User = Depends(page_require_section("criticisms"))):
    """انتقادات و پیشنهادات ثبت‌شده در همهٔ فرم‌ها (نسخهٔ 1.9.0).

    گروه‌های استانی (مسئول اجرایی/مدیر کلینیک) به این بخش راه ندارند (1.14.0).
    """
    return templates.TemplateResponse(request, "criticisms.html", _ctx(user, page_title="انتقادات و پیشنهادات"))


@router.post("/viewas/start")
async def viewas_start(request: Request, user: User = Depends(page_user), db: Session = Depends(get_db)):
    if not user.is_admin_level:
        raise HTTPException(403, detail={"message": "این عملیات فقط برای مدیر سامانه مجاز است."})
    """شروع «مشاهده به‌عنوان استان» — نسخهٔ 1.20.0 (بند ۶ سفارش).

    مدیر سامانه بدون ورود با رمز کاربر استان، پنل او را فقط‌خواندنی می‌بیند؛
    رمز کاربر هیچ تغییری نمی‌کند و کاربر استان بعداً با رمز فعلی خودش وارد
    می‌شود (بدون پیام تغییر اجباری رمز). شروع دسترسی در لاگ فعالیت ثبت می‌شود.
    """
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    try:
        target_id = int(payload.get("user_id"))
    except (TypeError, ValueError):
        raise HTTPException(422, detail={"message": "شناسهٔ کاربر معتبر نیست."})
    target = db.get(User, target_id)
    if target is None:
        raise HTTPException(404, detail={"message": "کاربر یافت نشد."})
    if target.is_admin_level:
        raise HTTPException(422, detail={"message": "مشاهده به‌عنوان فقط برای پنل کاربران استان است، نه مدیران سامانه."})
    if not target.is_active:
        raise HTTPException(422, detail={"message": "حساب این کاربر غیرفعال است."})
    if target.id == user.id:
        raise HTTPException(422, detail={"message": "برای مشاهدهٔ پنل خودتان نیازی به این قابلیت نیست."})
    response = JSONResponse({
        "redirect": f"{APP_PREFIX}/",
        "message": f"در حال مشاهدهٔ پنل {target.full_name} (فقط‌خواندنی).",
    })
    response.set_cookie(
        VIEWAS_COOKIE,
        make_viewas_token(user.id, target.id),
        max_age=VIEWAS_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
    )
    log_activity(
        db, request, user, "impersonation_start",
        f"شروع مشاهدهٔ پنل استان — کاربر {target.username} ({target.full_name})، فقط‌خواندنی",
    )
    db.commit()
    return response


@router.post("/viewas/end")
def viewas_end(request: Request, db: Session = Depends(get_db)):
    """پایان «مشاهده به‌عنوان استان» — بازگشت به نشست مدیر + ثبت پایان دسترسی."""
    uid = read_session_token(request.cookies.get(SESSION_COOKIE))
    admin = db.get(User, uid) if uid else None
    imp = impersonation_info(request, db)
    response = RedirectResponse(f"{APP_PREFIX}/users", status_code=303)
    response.delete_cookie(VIEWAS_COOKIE, path="/")
    if imp is not None and admin is not None and admin.id == imp[0].id:
        log_activity(
            db, request, admin, "impersonation_end",
            f"پایان مشاهدهٔ پنل استان — کاربر {imp[1].username} ({imp[1].full_name})",
        )
        db.commit()
    return response


@router.get("/users", response_class=HTMLResponse)
def users_page(request: Request, user: User = Depends(page_admin), db: Session = Depends(get_db)):
    from ..constants import LEVEL_LABELS, LAYER_LABELS, PERMISSIONS
    from ..forms_registry import enabled_forms
    from ..services.roles import list_roles, serialize_role

    return templates.TemplateResponse(
        request,
        "users.html",
        _ctx(
            user,
            page_title="مدیریت کاربران",
            levels=[{"value": lv, "label": LEVEL_LABELS[lv]} for lv in ("admin", "user")],
            # نقش‌ها از جدول roles — شامل نقش‌های سفارشی هم می‌شود
            roles=[serialize_role(db, r) for r in list_roles(db)],
            permissions=[{"value": key, "label": label} for key, label in PERMISSIONS],
            forms=enabled_forms(),  # برای گزینه‌های «فرم‌های مجاز» کاربر
            # لایه‌های دسترسی سازمانی (نسخهٔ 1.9.0): سطح استان / ادارهٔ استان
            access_layers=[{"value": key, "label": label} for key, label in LAYER_LABELS.items()],
        ),
    )


@router.get("/roles", response_class=HTMLResponse)
def roles_page(request: Request, user: User = Depends(page_admin), db: Session = Depends(get_db)):
    from ..constants import LEVEL_LABELS, PERMISSIONS
    from ..services.roles import list_roles, serialize_role

    return templates.TemplateResponse(
        request,
        "roles.html",
        _ctx(
            user,
            page_title="مدیریت نقش‌ها",
            levels=[{"value": lv, "label": LEVEL_LABELS[lv]} for lv in ("admin", "user")],
            permissions=[{"value": key, "label": label} for key, label in PERMISSIONS],
            roles=[serialize_role(db, r) for r in list_roles(db)],
        ),
    )


@router.get("/logs", response_class=HTMLResponse)
def logs_page(request: Request, user: User = Depends(page_admin)):
    return templates.TemplateResponse(request, "logs.html", _ctx(user, page_title="لاگ فعالیت‌ها"))


@router.get("/api-keys", response_class=HTMLResponse)
def api_keys_page(request: Request, user: User = Depends(page_admin)):
    return templates.TemplateResponse(request, "api_keys.html", _ctx(user, page_title="کلیدهای وب‌سرویس"))


@router.get("/print/{survey_id}", response_class=HTMLResponse)
def print_page(survey_id: int, request: Request, user: User = Depends(page_require_perm(PERM_PRINT)), db: Session = Depends(get_db)):
    from ..forms_registry import DEFAULT_FORM_KEY, form_by_key
    from ..models import Survey
    from ..services.sheet import build_sheet_context

    s = db.get(Survey, survey_id)
    if s is None:
        # نسخهٔ 1.21.0: صفحهٔ توضیحی به‌جای JSON خام
        return _form_error(
            request, user, 404,
            "رکورد یافت نشد",
            "رکوردی با این شناسه در سامانه ثبت نشده است؛ ممکن است حذف شده باشد یا نشانی ناقص باشد.",
        )
    from ..services.scope import can_view_record

    if not can_view_record(user, s, db):
        return _form_error(
            request, user, 403,
            "این رکورد در محدودهٔ دسترسی شما نیست",
            "شما فقط رکوردهای استان/فرم‌های مجاز خودتان را می‌بینید؛ این رکورد خارج از همان محدوده است.",
        )
    form_key = s.form_key or DEFAULT_FORM_KEY
    form = form_by_key(form_key)
    # هر فرم قالب چاپ خودش را دارد (عین فایل نمونهٔ همان فرم)
    template_name = form["sheet_template"] if form else "sheet.html"
    ctx = _ctx(user, **build_sheet_context(db, s, interactive=True))
    return templates.TemplateResponse(request, template_name, ctx)

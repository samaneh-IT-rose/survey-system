# -*- coding: utf-8 -*-
"""متون و برچسب‌های قابل ویرایش هر فرم — نسخهٔ 1.15.0.

«نوشته‌های» همهٔ فرم‌ها (برچسب نام و امضای مسئول اجرایی، عنوان بخش
مشخصات، برچسب شماره تماس و تاریخ، عنوان بخش ۴، برچسب نقاط قوت،
برچسب انتقادات و پیشنهادات و برچسب فیلدهای متنی فرم مورد حاد) از این
خدمت خوانده می‌شوند:

- پیش‌فرض‌ها در کد همین‌جاست (عین فایل نمونه/آخرین درخواست سفارش‌دهنده)؛
- اگر مدیر سامانه از صفحهٔ «مدیریت الگو» متنی را عوض کند، در جدول
  form_texts ذخیره می‌شود و همان نمایش داده می‌شود؛
- اگر ردیفی در جدول نباشد، پیش‌فرض کد استفاده می‌شود — هیچ چیزی خراب
  نمی‌شود و به‌روزرسانی هم دادهٔ فعلی را از بین نمی‌برد.

نکتهٔ نسخهٔ 1.15.0: برچسب‌های «کارشناس نظارت حرفه‌ای» در همهٔ فرم‌ها به
«مسئول اجرایی» تغییر کرد (درخواست سفارش‌دهنده) — این تغییر همین‌جا به‌عنوان
پیش‌فرض اعمال شده و از مدیریت الگو هم قابل ویرایش است.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..forms_registry import all_forms, form_by_key
from ..models import FormText

# ── پیش‌فرض‌های مشترک همهٔ فرم‌ها ──
COMMON_TEXT_DEFAULTS: dict[str, str] = {
    "supervisor_name_label": "نام و نام خانوادگی مسئول اجرایی",
    "supervisor_signature_label": "امضای مسئول اجرایی",
    "criticism_label": "انتقادات و پیشنهادات",
}

# برچسب‌های اختیاری که فقط بعضی فرم‌ها دارند (از رجیستری فرم می‌آیند)
REGISTRY_TEXT_NAMES = (
    "subject_label",
    "phone_label",
    "service_date_label",
    "section4_title",
    "strengths_label",
)

# برچسب فارسی هر کلید — در کارت «متون و برچسب‌های فرم» نمایش داده می‌شود
TEXT_LABELS: dict[str, str] = {
    "subject_label": "عنوان بخش مشخصات",
    "phone_label": "برچسب شماره تماس",
    "service_date_label": "برچسب تاریخ دریافت خدمت",
    "section4_title": "عنوان بخش ۴ فرم",
    "strengths_label": "برچسب نقاط قوت",
    "supervisor_name_label": "نام و نام خانوادگی مسئول اجرایی",
    "supervisor_signature_label": "امضای مسئول اجرایی",
    "criticism_label": "برچسب انتقادات و پیشنهادات",
    "age_label": "برچسب سن",
    "address_label": "برچسب نشانی",
}

# کلیدهای فیلدهای متنی فرم مورد حاد — برچسب پیش‌فرض از services/acute.py می‌آید
ACUTE_TEXT_KEYS: tuple[str, ...] = (
    "current_danger",
    "psych_disorders",
    "hospitalization",
    "suicide_attempt",
    "risk_factors",
    "protective_factors",
    "immediate_action",
    "notify_person",
    "referral_datetime",
    "referral_destination",
    "contact_result",
)


def text_defaults_for(form_key: str) -> dict[str, str]:
    """پیش‌فرض‌های متنی یک فرم — از رجیستری + مشترک‌ها (+ فیلدهای حاد)."""
    form = form_by_key(form_key)
    if form is None:
        return dict(COMMON_TEXT_DEFAULTS)
    out: dict[str, str] = {}
    for name in REGISTRY_TEXT_NAMES:
        if form.get(name):
            out[name] = str(form[name])
    out.update(COMMON_TEXT_DEFAULTS)
    if form.get("kind") == "case":
        from .acute import ACUTE_TEXT_FIELDS, acute_field_label

        out["age_label"] = "سن"
        out["address_label"] = "نشانی"
        for key, _, _ in ACUTE_TEXT_FIELDS:
            out[key] = acute_field_label(key)
    return out


def get_form_texts(db: Session, form_key: str) -> dict[str, str]:
    """متن فعلی هر برچسب یک فرم — مقدار دیتابیس، وگرنه پیش‌فرض کد."""
    defaults = text_defaults_for(form_key)
    rows = db.scalars(
        select(FormText).where(FormText.form_key == form_key)
    ).all()
    for r in rows:
        if r.name in defaults and (r.value or "").strip():
            defaults[r.name] = r.value
    return defaults


def effective_form(db: Session, form: dict) -> dict:
    """ادغام برچسب‌های قابل ویرایش در دیکشنری فرم — برای صفحات ثبت و چاپ.

    کلیدهایی که در رجیستری/پیش‌فرض‌ها هستند با مقدار فعلی جایگزین می‌شوند؛
    بقیهٔ کلیدهای فرم دست‌نخورده می‌مانند.
    """
    texts = get_form_texts(db, form["key"])
    merged = dict(form)
    merged.update(texts)
    return merged


def acute_labels(db: Session) -> dict[str, str]:
    """برچسب‌های فعلی فیلدهای فرم حاد — برای صفحهٔ ثبت، چاپ و اکسل."""
    defaults: dict[str, str] = {
        "age_label": "سن",
        "address_label": "نشانی",
    }
    from .acute import ACUTE_TEXT_FIELDS, acute_field_label

    for key, _, _ in ACUTE_TEXT_FIELDS:
        defaults[key] = acute_field_label(key)
    rows = db.scalars(select(FormText).where(FormText.form_key == "acute")).all()
    for r in rows:
        if r.name in defaults and (r.value or "").strip():
            defaults[r.name] = r.value
    return defaults


def save_form_texts(db: Session, form_key: str, values: dict[str, str]) -> int:
    """ذخیرهٔ متن جدید برچسب‌ها — فقط کلیدهای شناخته‌شدهٔ همان فرم پذیرفته می‌شود."""
    allowed = text_defaults_for(form_key)
    rows = {
        r.name: r
        for r in db.scalars(select(FormText).where(FormText.form_key == form_key)).all()
    }
    saved = 0
    for name, value in (values or {}).items():
        if name not in allowed:
            continue
        value = str(value or "").strip()
        if not value or value == allowed[name]:
            # برگشت به پیش‌فرض = پاک‌کردن ردیف (رفتار شفاف برای مدیر)
            if name in rows:
                db.delete(rows[name])
                saved += 1
            continue
        row = rows.get(name)
        if row is None:
            db.add(FormText(form_key=form_key, name=name, value=value))
        else:
            row.value = value
        saved += 1
    db.commit()
    return saved


def ensure_form_texts(db: Session) -> int:
    """درج اولیهٔ متن پیش‌فرض هر فرم در جدول — idempotent.

    فقط ردیف‌های نایجادشده درج می‌شوند؛ تغییرهای بعدی مدیر دست‌نخورده می‌مانند.
    """
    created = 0
    for f in all_forms():
        key = f["key"]
        if not f.get("enabled"):
            continue
        existing = {
            r.name
            for r in db.scalars(select(FormText).where(FormText.form_key == key)).all()
        }
        for name, value in text_defaults_for(key).items():
            if name in existing:
                continue
            db.add(FormText(form_key=key, name=name, value=value))
            created += 1
    if created:
        db.commit()
    return created

# -*- coding: utf-8 -*-
"""دادهٔ اختصاصی «فرم ارزشیابی کارگاه‌های آموزشی» — نسخهٔ 1.20.0.

مطابق فایل نمونهٔ کارفرما (amoozesh_form.docx):
- چهار فیلد مشخصات: عنوان کارگاه، نام استاد، تاریخ برگزاری، محل برگزاری
- پانزده سؤال چهارگزینه‌ای (عالی/خوب/متوسط/ضعیف) — در جدول سؤال‌های الگو
- سؤال ۲۰: «چگونه از برگزاری کارگاه‌ها اطلاع پیدا کردید؟» با چند انتخاب
- بخش «انتقادات و پیشنهادات» اختیاری — در ستون مشترک criticism ذخیره می‌شود

دادهٔ چهار فیلد مشخصات + گزینه‌های اطلاع‌رسانی در ستون surveys.extra_data
(JSON) ذخیره می‌شود؛ پاسخ سؤال‌ها مثل بقیهٔ فرم‌ها در SurveyAnswer.
"""
from __future__ import annotations

import json

from ..utils.jalali import parse_jalali_str

# ارقام فارسی/عربی → لاتین — مثل validation.py
DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_digits(value: str) -> str:
    return value.translate(DIGIT_MAP) if isinstance(value, str) else ""

# گزینه‌های سؤال ۲۰ — عین فایل نمونه
INFO_SOURCE_OPTIONS: list[str] = [
    "سایت",
    "پست الکترونیک",
    "پوستر",
    "پیام تلفنی",
    "دوستان",
    "اساتید",
    "سایر",
]

# برچسب‌های چهار فیلد مشخصات — عین فایل نمونه
FIELD_LABELS: dict[str, str] = {
    "workshop_title": "عنوان کارگاه",
    "professor_name": "نام استاد",
    "workshop_date": "تاریخ برگزاری",
    "workshop_location": "محل برگزاری",
}


def parse_workshop_data(raw: str) -> dict:
    """JSON ذخیره‌شدهٔ extra_data را به dict تمیز تبدیل می‌کند — بدون خطا."""
    if not raw:
        return {k: "" for k in FIELD_LABELS} | {"info_source": []}
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    out: dict = {}
    for key in FIELD_LABELS:
        out[key] = str(data.get(key) or "")
    src = data.get("info_source")
    out["info_source"] = [str(x) for x in src if isinstance(x, str)] if isinstance(src, list) else []
    return out


def workshop_data_to_json(clean: dict) -> str:
    """dict تمیز اعتبارسنجی‌شده را برای ستون extra_data آماده می‌کند."""
    payload = {key: clean.get(key, "") for key in FIELD_LABELS}
    payload["info_source"] = clean.get("info_source", [])
    return json.dumps(payload, ensure_ascii=False)


def validate_workshop_data(data: dict) -> tuple[dict, dict[str, str]]:
    """اعتبارسنجی فیلدهای اختصاصی فرم کارگاه — خروجی: (clean، errors)."""
    errors: dict[str, str] = {}
    clean: dict = {}

    title = str(data.get("workshop_title") or "").strip()
    if len(title) < 2:
        errors["workshop_title"] = "عنوان کارگاه را وارد کنید."
    elif len(title) > 200:
        errors["workshop_title"] = "عنوان کارگاه حداکثر ۲۰۰ نویسه است."
    clean["workshop_title"] = title

    professor = str(data.get("professor_name") or "").strip()
    if len(professor) < 2:
        errors["professor_name"] = "نام استاد را وارد کنید."
    elif len(professor) > 120:
        errors["professor_name"] = "نام استاد حداکثر ۱۲۰ نویسه است."
    clean["professor_name"] = professor

    raw_date = str(data.get("workshop_date") or "").strip()
    if not raw_date:
        errors["workshop_date"] = "تاریخ برگزاری را وارد کنید."
    else:
        parsed = parse_jalali_str(normalize_digits(raw_date))
        if parsed is None:
            errors["workshop_date"] = "تاریخ برگزاری نامعتبر است؛ قالب درست مانند ۱۴۰۵/۰۸/۰۵ است."
            clean["workshop_date"] = raw_date
        else:
            jy, jm, jd = parsed
            clean["workshop_date"] = f"{jy:04d}/{jm:02d}/{jd:02d}"

    location = str(data.get("workshop_location") or "").strip()
    if len(location) < 2:
        errors["workshop_location"] = "محل برگزاری را وارد کنید."
    elif len(location) > 200:
        errors["workshop_location"] = "محل برگزاری حداکثر ۲۰۰ نویسه است."
    clean["workshop_location"] = location

    raw_src = data.get("info_source")
    picked: list[str] = []
    if isinstance(raw_src, list):
        for item in raw_src:
            val = str(item or "").strip()
            if val in INFO_SOURCE_OPTIONS and val not in picked:
                picked.append(val)
    clean["info_source"] = picked  # اختیاری — خالی مجاز است
    return clean, errors


# ── ستون‌های اختصاصی فرم کارگاه در «استخراج داده» — نسخهٔ 1.21.0 ──
# چهار فیلد مشخصات + منابع اطلاع‌رسانی؛ مثل فیلدهای فرم حاد با توکن «w:کلید»
WORKSHOP_EXTRACT_LABELS: dict[str, str] = {
    **FIELD_LABELS,
    "info_source": "منابع اطلاع‌رسانی",
}


def workshop_column_keys() -> list[str]:
    """ترتیب استاندارد ستون‌های اختصاصی کارگاه در استخراج داده."""
    return list(WORKSHOP_EXTRACT_LABELS.keys())


def workshop_field_label(key: str) -> str:
    """برچسب فارسی یک فیلد اختصاصی کارگاه."""
    return WORKSHOP_EXTRACT_LABELS.get(key, key)


def workshop_cell_value(data: dict, key: str) -> str:
    """مقدار یک ستون اختصاصی کارگاه برای استخراج/اکسل — منابع با «، » جمع می‌شود."""
    if key == "info_source":
        return "، ".join(data.get("info_source") or [])
    return data.get(key, "")

# -*- coding: utf-8 -*-
"""فرم ارزیابی و مدیریت مورد حاد (حضوری) — گزینه‌ها، برچسب‌ها و اعتبارسنجی.

این فرم برخلاف فرم‌های رضایت‌سنجی جدول امتیازدهی و وضعیت تماس ندارد؛
به‌جای آن «نوع خطر»، «نوع ارجاع» و «شدت و فوریت» با چک‌باکس و بقیهٔ
بخش‌ها با متن آزاد روی خطوط نقطه‌چین تکمیل می‌شود (عین فایل نمونهٔ
RS-PS-14-01). داده‌های اختصاصی این فرم به‌صورت JSON در ستون
surveys.acute_data ذخیره می‌شود.

متن‌های گزینه‌ها و برچسب‌ها عین فایل نمونهٔ سفارش‌دهنده است.
"""
from __future__ import annotations

import json

# ── نوع خطر — عین نمونه (سایر + توضیحات جدا ذخیره می‌شود) ──
ACUTE_RISK_TYPES: list[str] = [
    "افکار خودکشی یا آسیب به خود",
    "قصد یا اقدام به خودکشی",
    "آسیب به دیگران",
    "کودک آزاری",
    "خشونت",
    "بحران شدید",
]

# ── نوع ارجاع — عین نمونه ──
ACUTE_REFERRAL_TYPES: list[str] = [
    "روانشناس",
    "روانپزشک",
    "مددکاری",
    "مرکز درمانی",
    "اورژانس اجتماعی",
    "اورژانس",
    "کلینیک رز استان",
]

# ── شدت و فوریت — سه سطح (روی برگه فقط یکی تیک می‌خورد) ──
# نسخهٔ 1.15.0: از جدول acute_options (kind="severity") خوانده می‌شود و از
# «مدیریت الگو» قابل ویرایش/افزودن/حذف است؛ این فهرست فقط پیش‌فرض اولیه است.
ACUTE_SEVERITY_LEVELS: list[str] = [
    "سطح ۱ (نیازمند پایش)",
    "سطح ۲ (متوسط)",
    "سطح ۳ (بالا)",
]

# ── فیلدهای متنی فرم حاد — (کلید JSON، برچسب رسمی نمونه، سقف نویسه) ──
# برچسب‌ها در خروجی اکسل و استخراج داده استفاده می‌شوند.
ACUTE_TEXT_FIELDS: list[tuple[str, str, int]] = [
    ("current_danger", "افکار یا رفتار خطرناک فعلی", 1500),
    ("psych_disorders", "اختلالات روانپزشکی", 1000),
    ("hospitalization", "سابقه بستری در بیمارستان روانپزشکی", 1000),
    ("suicide_attempt", "سابقه اقدام به خودکشی", 1000),
    ("risk_factors", "عوامل خطر، برنامه، قصد یا دسترسی به وسیله", 1000),
    ("protective_factors", "عوامل محافظت کننده و حمایت در دسترس", 1000),
    ("immediate_action", "اقدام فوری انجام شده", 1500),
    ("notify_person", "مسئول اطلاع‌رسانی یا ارجاع", 300),
    ("referral_datetime", "روز و ساعت ارجاع", 100),
    ("referral_destination", "مرجع ارجاع شده", 300),
    ("contact_result", "نتیجه تماس و پذیرش مقصد", 2000),
]

# فیلدهای کوتاه جدا از فهرست متنی بالا (سن و نشانی)
ACUTE_AGE_MAX = 3
ACUTE_ADDRESS_MAX = 500
ACUTE_OTHER_MAX = 300

# کلیدهای مجاز JSON فیلدهای فرم حاد — برای پاک‌سازی ورودی
_ACUTE_ALLOWED_KEYS = (
    {"age", "address", "risk_types", "risk_other", "referral_types", "referral_other", "severity"}
    | {key for key, _, _ in ACUTE_TEXT_FIELDS}
)

# برچسب ستون‌های فیلدهای سن/نشانی در خروجی‌ها
ACUTE_EXTRA_LABELS: dict[str, str] = {
    "age": "سن",
    "address": "نشانی",
    "risk_types": "نوع خطر",
    "risk_other": "سایر (توضیحات نوع خطر)",
    "referral_types": "نوع ارجاع",
    "referral_other": "سایر (توضیحات نوع ارجاع)",
    "severity": "شدت و فوریت",
}


def empty_acute_data() -> dict:
    """ساختار پیش‌فرض خالی داده‌های فرم حاد."""
    out: dict = {
        "age": "",
        "address": "",
        "risk_types": [],
        "risk_other": "",
        "referral_types": [],
        "referral_other": "",
        "severity": "",
    }
    for key, _, _ in ACUTE_TEXT_FIELDS:
        out[key] = ""
    return out


def parse_acute_data(raw: str | None) -> dict:
    """خواندن امن JSON ستون acute_data — دادهٔ خراب/خالی → ساختار پیش‌فرض."""
    data = empty_acute_data()
    if not raw:
        return data
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return data
    if not isinstance(parsed, dict):
        return data
    for key in _ACUTE_ALLOWED_KEYS:
        if key in parsed and parsed[key] is not None:
            data[key] = parsed[key]
    # انواع لیستی — اطمینان از نوع
    for key in ("risk_types", "referral_types"):
        if not isinstance(data[key], list):
            data[key] = []
    return data


def _clean_choice_list(raw, allowed: list[str], key: str, errors: dict) -> list[str]:
    """پاک‌سازی فهرست چک‌باکس‌ها — فقط گزینه‌های مجاز پذیرفته می‌شود."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        errors[key] = "مقادیر این بخش باید فهرست گزینه‌ها باشد."
        return []
    out: list[str] = []
    for item in raw:
        text = str(item or "").strip()
        if text and text in allowed and text not in out:
            out.append(text)
    return out


def validate_acute_data(
    raw: dict,
    *,
    risk_allowed: list[str] | None = None,
    referral_allowed: list[str] | None = None,
    severity_allowed: list[str] | None = None,
) -> tuple[dict, dict[str, str]]:
    """بررسی و پاک‌سازی داده‌های اختصاصی فرم مورد حاد.

    همهٔ فیلدها اختیاری‌اند (برگه را می‌توان نیمه‌کاره هم ثبت کرد)؛ فقط
    طول متن‌ها و عضویت گزینه‌ها کنترل می‌شود. خروجی: (دادهٔ پاک، خطاها).
    """
    errors: dict[str, str] = {}
    clean = empty_acute_data()
    raw = raw if isinstance(raw, dict) else {}

    def _text(key: str, max_len: int) -> str:
        val = str(raw.get(key) or "").strip()
        if len(val) > max_len:
            errors[key] = "این فیلد طولانی‌تر از حد مجاز است."
        return val[:max_len]

    clean["age"] = _text("age", ACUTE_AGE_MAX)
    if clean["age"] and not clean["age"].isdigit():
        errors["age"] = "سن باید فقط عدد باشد."
    clean["address"] = _text("address", ACUTE_ADDRESS_MAX)

    clean["risk_types"] = _clean_choice_list(
        raw.get("risk_types"), (risk_allowed if risk_allowed is not None else ACUTE_RISK_TYPES) + ["سایر"], "risk_types", errors
    )
    clean["risk_other"] = _text("risk_other", ACUTE_OTHER_MAX)
    clean["referral_types"] = _clean_choice_list(
        raw.get("referral_types"),
        (referral_allowed if referral_allowed is not None else ACUTE_REFERRAL_TYPES) + ["سایر"],
        "referral_types",
        errors,
    )
    clean["referral_other"] = _text("referral_other", ACUTE_OTHER_MAX)

    severity = str(raw.get("severity") or "").strip()
    sev_ok = severity_allowed if severity_allowed is not None else ACUTE_SEVERITY_LEVELS
    if severity and severity not in sev_ok:
        errors["severity"] = "سطح شدت و فوریت معتبر نیست."
    clean["severity"] = severity

    for key, _, max_len in ACUTE_TEXT_FIELDS:
        clean[key] = _text(key, max_len)
    return clean, errors


def acute_data_to_json(clean: dict) -> str:
    """ذخیرهٔ دادهٔ پاک به‌صورت JSON فشرده."""
    return json.dumps(clean, ensure_ascii=False, separators=(",", ":"))


def acute_field_label(key: str) -> str:
    """برچسب فارسی یک فیلد فرم حاد — برای اکسل/استخراج."""
    for k, label, _ in ACUTE_TEXT_FIELDS:
        if k == key:
            return label
    return ACUTE_EXTRA_LABELS.get(key, key)


def acute_column_keys() -> list[str]:
    """ترتیب استاندارد ستون‌های فرم حاد در خروجی اکسل/استخراج."""
    return [
        "age",
        "address",
        "severity",
        "risk_types",
        "risk_other",
        "referral_types",
        "referral_other",
        *(key for key, _, _ in ACUTE_TEXT_FIELDS),
    ]


def acute_cell_value(data: dict, key: str) -> str:
    """مقدار یک ستون برای خروجی اکسل/استخراج — لیست‌ها با «، » به هم می‌چسبند.

    گزینهٔ «سایر» به‌همراه توضیحاتش به‌شکل «سایر (توضیح)» می‌آید تا در اکسل تکرار نشود.
    """
    val = data.get(key)
    if isinstance(val, list):
        other_key = "risk_other" if key == "risk_types" else "referral_other"
        other = str(data.get(other_key) or "").strip()
        has_other = "سایر" in val
        parts = [str(v).strip() for v in val if str(v).strip() and str(v) != "سایر"]
        text = "، ".join(parts)
        if has_other or other:
            text = (text + "، " if text else "") + (f"سایر ({other})" if other else "سایر")
        return text
    return str(val or "")


# ═══════════ گزینه‌های دیتابیسی فرم حاد (نسخهٔ 1.14.0) ═══════════
# «نوع خطر» و «نوع ارجاع» از این نسخه در جدول acute_options ذخیره می‌شوند
# تا از صفحهٔ «مدیریت الگو» قابل ویرایش/افزودن/حذف باشند. اگر جدول برای
# یک kind خالی باشد، فهرست ثابت کد (عین فایل نمونه) به‌عنوان پیش‌فرض
# برمی‌گردد — پس هیچ چیز خراب نمی‌شود.


def acute_options_for(db, kind: str, *, active_only: bool = True) -> list[str]:
    """فهرست متن گزینه‌های فعال فرم حاد از جدول — با برگشت به فهرست ثابت کد.

    kind = risk / referral / severity (نسخهٔ 1.15.0).
    """
    from sqlalchemy import select

    from ..models import AcuteOption

    fallback = {
        "risk": ACUTE_RISK_TYPES,
        "referral": ACUTE_REFERRAL_TYPES,
        "severity": ACUTE_SEVERITY_LEVELS,
    }.get(kind, [])
    rows = db.scalars(
        select(AcuteOption)
        .where(AcuteOption.kind == kind)
        .order_by(AcuteOption.display_order, AcuteOption.id)
    ).all()
    if not rows:
        # جدول هنوز پر نشده (یا دیتابیس قدیمی) — فهرست رسمی کد
        return list(fallback)
    return [r.text for r in rows if r.is_active or not active_only]


def ensure_acute_options(db) -> None:
    """پر کردن اولیهٔ جدول گزینه‌های فرم حاد — idempotent (نسخهٔ 1.15.1).

    فقط وقتی برای یک kind هیچ سطری نیست، فهرست رسمی کد درج می‌شود؛
    تغییرهای بعدی مدیر دست‌نخورده می‌مانند. گزینه‌هایی که مدیر حذف کرده
    (سنگ‌قبر) در صورت خالی‌شدن کامل فهرست، دوباره ساخته نمی‌شوند.
    """
    from sqlalchemy import func, select

    from ..models import AcuteOption
    from .tombstones import tombstone_keys

    dead = tombstone_keys(db)
    for kind, defaults in (
        ("risk", ACUTE_RISK_TYPES),
        ("referral", ACUTE_REFERRAL_TYPES),
        ("severity", ACUTE_SEVERITY_LEVELS),
    ):
        count = db.scalar(select(func.count()).select_from(AcuteOption).where(AcuteOption.kind == kind))
        if count:
            continue
        for i, text in enumerate(defaults, start=1):
            if (kind, text.strip()) in dead:
                # مدیر این گزینه را حذف کرده — بازسازی نشود (1.15.1)
                continue
            db.add(AcuteOption(kind=kind, text=text, display_order=i, is_active=True))
        db.commit()

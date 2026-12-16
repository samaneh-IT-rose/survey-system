# -*- coding: utf-8 -*-
"""فهرست فرم‌های نظرسنجی سامانه — منوی «فرم‌های نظرسنجی» از همین فهرست ساخته می‌شود.

برای افزودن فرم جدید بعداً فقط کافی است یک مورد به SURVEY_FORMS اضافه شود
(و الگوی پیش‌فرضش در seed_data/defaults.py تعریف شود)؛ منوی ناوبری، صفحهٔ ثبت،
نمای چاپ، آرشیو و داشبورد به‌صورت خودکار آن را می‌شناسند.

هر فرم:
  key              — شناسهٔ یکتا (در ستون form_key رکوردها و form_keys الگوها)
  title            — عنوان رسمی کامل فرم (عین فایل نمونه) — در منو و سربرگ چاپ
  short_title      — برچسب کوتاه برای فیلترها و نمودارها
  url              — مسیر صفحهٔ ثبت (نسبت به پیشوند /app)
  sheet_template   — قالب نمای چاپ (عین فایل نمونهٔ همان فرم)
  subject_label    — عنوان بخش مشخصات (عین نمونهٔ همان فرم)
  phone_label      — برچسب فیلد شماره تماس (عین نمونه)
  service_date_label — برچسب تاریخ دریافت خدمت (عین نمونه)
  section4_title   — عنوان بخش ۴ فرم ثبت (عین نمونه)
  has_strengths    — آیا بخش «نقاط قوت و پیشنهاد بهبود» دارد؟ (فرم تلفنی: بله)
  strengths_label  — برچسب فیلد نقاط قوت (فقط وقتی has_strengths=True؛ نام خدمت همان فرم)
  overall_question — سؤال «رضایت کل» آن فرم برای تحلیل تلفیقی بین‌فرمی
  enabled          — اگر False شود، فرم از منو/ثبت/گزارش‌ها حذف می‌شود
  kind             — «survey» = فرم رضایت‌سنجی (جدول امتیاز + وضعیت تماس)
                     «case» = فرم موردی/بالدیسی (مثل مورد حاد — بدون جدول امتیاز)
  form_code        — کد رسمی سربرگ نسخهٔ چاپی (عین فایل نمونهٔ همان فرم)
"""
from __future__ import annotations

SURVEY_FORMS: list[dict] = [
    {
        # نسخهٔ 1.15.0 — فرم تلفنی دو نوع دارد: «۱۶۰۵» و «نواتل».
        # هر دو از نظر ساختار دقیقاً یک فرم‌اند (سؤال‌های مشترک، الگوی چاپ
        # sheet_tel) و فقط عنوان/کلیدشان فرق دارد تا در منوی «فرم‌ها»،
        # آرشیو، داشبورد و اکسل جداگانه شمرده شوند.
        "key": "tel1605",
        "title": "فرم رضایت‌سنجی مراجعین مشاوره تلفنی (۱۶۰۵)",
        "short_title": "تلفنی (۱۶۰۵)",
        "url": "/form/tel1605",
        "sheet_template": "sheet_tel.html",
        "subject_label": "مشخصات مصاحبه‌شونده",
        "phone_label": "شماره تماس",
        "service_date_label": "تاریخ دریافت خدمت (شمسی)",
        "section4_title": "نقاط قوت، پیشنهاد بهبود و نظارت حرفه‌ای",
        "has_strengths": True,
        "strengths_label": "نقاط قوت مشاوره تلفنی",
        "overall_question": "رضایت کلی از جلسه مشاوره",
        "enabled": True,
        "kind": "survey",
        "form_code": "RS-PS-09-01",
    },
    {
        "key": "navatel",
        "title": "فرم رضایت‌سنجی مراجعین مشاوره تلفنی (نواتل)",
        "short_title": "تلفنی (نواتل)",
        "url": "/form/navatel",
        "sheet_template": "sheet_tel.html",
        "subject_label": "مشخصات مصاحبه‌شونده",
        "phone_label": "شماره تماس",
        "service_date_label": "تاریخ دریافت خدمت (شمسی)",
        "section4_title": "نقاط قوت، پیشنهاد بهبود و نظارت حرفه‌ای",
        "has_strengths": True,
        "strengths_label": "نقاط قوت مشاوره تلفنی",
        "overall_question": "رضایت کلی از جلسه مشاوره",
        "enabled": True,
        "kind": "survey",
        "form_code": "RS-PS-09-01",
    },
    {
        # نسخهٔ قدیمی فرم تلفنی (پیش از تفکیک ۱۶۰۵/نواتل) — غیرفعال؛ فقط
        # برای نمایش و چاپ رکوردهای قدیمی که form_key = "tel" دارند.
        "key": "tel",
        "title": "فرم رضایت‌سنجی مراجعین مشاوره تلفنی",
        "short_title": "مشاورهٔ تلفنی (قدیمی)",
        "url": "/form/tel",
        "sheet_template": "sheet_tel.html",
        "subject_label": "مشخصات مصاحبه‌شونده",
        "phone_label": "شماره تماس",
        "service_date_label": "تاریخ دریافت خدمت (شمسی)",
        "section4_title": "نقاط قوت، پیشنهاد بهبود و نظارت حرفه‌ای",
        "has_strengths": True,
        "strengths_label": "نقاط قوت مشاوره تلفنی",
        "overall_question": "رضایت کلی از جلسه مشاوره",
        "enabled": False,
        "kind": "survey",
        "form_code": "RS-PS-09-01",
    },
    {
        "key": "individual",
        "title": "فرم ثبت نظرسنجی مراجعین خدمات مشاوره فردی",
        "short_title": "مشاورهٔ فردی",
        "url": "/form/individual",
        "sheet_template": "sheet.html",
        "subject_label": "مشخصات مراجع",
        "phone_label": "شماره تماس مراجع",
        "service_date_label": "تاریخ دریافت خدمت",
        "section4_title": "نظارت حرفه‌ای",
        "has_strengths": False,
        "overall_question": "به طور کلی رضایت شما از کیفیت کلی جلسه مشاوره چقدر بود؟",
        "enabled": True,
        "kind": "survey",
        "form_code": "RS-PS-09-01",
    },
    {
        "key": "group",
        "title": "فرم رضایت‌سنجی مراجعین مشاوره گروهی",
        "short_title": "مشاورهٔ گروهی",
        "url": "/form/group",
        # از نسخهٔ 1.10.0 ساختار این فرم دقیقاً عین فرم تلفنی است (سربرگ، برچسب‌ها،
        # وضعیت‌های تماس، بخش نقاط قوت/پیشنهاد بهبود و نمای چاپ) — فقط عنوان و
        # ۶ سؤال رسمی گروهی فرق دارد.
        "sheet_template": "sheet_tel.html",
        "subject_label": "مشخصات مصاحبه‌شونده",
        "phone_label": "شماره تماس",
        "service_date_label": "تاریخ دریافت خدمت (شمسی)",
        "section4_title": "نقاط قوت، پیشنهاد بهبود و نظارت حرفه‌ای",
        "has_strengths": True,
        "strengths_label": "نقاط قوت جلسه مشاوره گروهی",
        # سؤال «رضایت» فرم گروهی برای «تحلیل تلفیقی همهٔ فرم‌ها»
        "overall_question": "از نحوه مدیریت جلسه و تسلط مشاور بر موضوع چقدر رضایت داشتید؟",
        "enabled": True,
        "kind": "survey",
        "form_code": "RS-PS-09-01",
    },
    {
        # فرم موردی/بالدیسی — عین فایل نمونهٔ RS-PS-14-01 (دو صفحه‌ای)
        # این فرم جدول امتیازدهی و وضعیت تماس ندارد؛ بخش‌ها: اطلاعات فردی،
        # ارزیابی اولیه (نوع خطر / نوع ارجاع / شدت و فوریت + متن آزاد)،
        # اطلاعات ارجاع و امضای کارشناس نظارت حرفه‌ای.
        # دادهٔ اختصاصی در ستون surveys.acute_data (JSON) ذخیره می‌شود.
        "key": "acute",
        "title": "فرم ارزیابی و مدیریت مورد حاد (حضوری)",
        "short_title": "مورد حاد حضوری",
        "url": "/form/acute",
        "sheet_template": "sheet_acute.html",
        "subject_label": "اطلاعات فردی",
        "phone_label": "شماره تماس",
        "service_date_label": "تاریخ",
        "section4_title": "اطلاعات ارجاع",
        "has_strengths": False,
        "overall_question": "",
        "enabled": True,
        "kind": "case",
        "form_code": "RS-PS-14-01",
    },
    {
        # فرم ارزشیابی کارگاه‌های آموزشی — نسخهٔ 1.20.0، مطابق فایل نمونهٔ کارفرما
        # (amoozesh_form.docx): چهار فیلد مشخصات + ۱۵ سؤال چهارگزینه‌ای
        # (عالی/خوب/متوسط/ضعیف) + سؤال اطلاع‌رسانی چندانتخابی + انتقادات اختیاری
        "key": "workshop",
        "title": "فرم ارزشیابی کارگاه‌های آموزشی",
        "short_title": "کارگاه آموزشی",
        "url": "/form/workshop",
        "sheet_template": "sheet_workshop.html",
        "subject_label": "مشخصات کارگاه",
        "phone_label": "",
        "service_date_label": "تاریخ برگزاری",
        "section4_title": "",
        "has_strengths": False,
        "overall_question": "",
        "enabled": True,
        "kind": "workshop",
        "form_code": "RS-PS-20-01",
    },
    # فرم‌های بعدی همین‌جا اضافه می‌شوند — منو و گزارش‌ها خودکار به‌روز می‌شوند.
]

FORM_KEYS: tuple[str, ...] = tuple(f["key"] for f in SURVEY_FORMS)

# فرم پیش‌فرض — مسیر /app/ به آن پرت می‌شود
# (نسخهٔ 1.15.0: اولین فرم فعال = تلفنی ۱۶۰۵)
DEFAULT_FORM_KEY = "tel1605"

# ── دسته‌بندی منوی «فرم‌ها» (نسخهٔ 1.15.0) ──
# منوی فرم‌ها دو بخش دارد: «نظرسنجی» و «پیگیری».
# قاعده: هر فرمی که واژهٔ «حاد» در عنوانش باشد → بخش «پیگیری»؛
# بقیه → بخش «نظرسنجی». فرم‌های بعدی خودکار دسته درست می‌گیرند.
MENU_CATEGORY_SURVEY = "نظرسنجی"
MENU_CATEGORY_FOLLOWUP = "پیگیری"


def menu_category(form: dict) -> str:
    """دستهٔ منوی فرم — بر اساس عنوان («حاد» → پیگیری، بقیه → نظرسنجی)."""
    return MENU_CATEGORY_FOLLOWUP if "حاد" in (form.get("title") or "") else MENU_CATEGORY_SURVEY


# ── فیلتر «نوع خدمت» داشبورد/آرشیو (نسخهٔ 1.15.0) ──
# کشویی ثابت با اسامی خدمت‌ها؛ هر اسم هم رکوردهای فرم(های) همان خدمت را
# می‌گیرد و هم رکوردهایی که در فیلد متنی «نوع خدمت» همان واژه را دارند.
SERVICE_TYPE_OPTIONS: list[str] = ["تلفنی", "فردی", "گروهی", "کارگاه آموزشی", "حاد"]
SERVICE_TYPE_FORM_MAP: dict[str, tuple[str, ...]] = {
    "تلفنی": ("tel", "tel1605", "navatel"),
    "فردی": ("individual",),
    "گروهی": ("group",),
    "کارگاه آموزشی": ("workshop",),
    "حاد": ("acute",),
}


def enabled_forms() -> list[dict]:
    """فهرست فرم‌های فعال برای نمایش در منوی ناوبری و صفحه‌های گزارش."""
    return [dict(f) for f in SURVEY_FORMS if f.get("enabled")]


def grouped_enabled_forms() -> dict[str, list[dict]]:
    """فرم‌های فعال به تفکیک دستهٔ منو («نظرسنجی» / «پیگیری») — به ترتیب رجیستری."""
    out: dict[str, list[dict]] = {MENU_CATEGORY_SURVEY: [], MENU_CATEGORY_FOLLOWUP: []}
    for f in enabled_forms():
        out.setdefault(menu_category(f), []).append(f)
    return out


def all_forms() -> list[dict]:
    """همهٔ فرم‌های ثبت‌شده در ریجستری (حتی غیرفعال)."""
    return [dict(f) for f in SURVEY_FORMS]


def form_by_key(key: str | None) -> dict | None:
    """یافتن فرم با شناسهٔ یکتا؛ کلید نامعتبر → None."""
    if not key:
        return None
    return next((f for f in SURVEY_FORMS if f["key"] == key), None)


def form_title(key: str | None) -> str:
    """عنوان رسمی فرم؛ کلید ناشناخته → کلید خودش برمی‌گردد."""
    f = form_by_key(key)
    return f["title"] if f else (key or "")


def form_short_title(key: str | None) -> str:
    f = form_by_key(key)
    return f["short_title"] if f else (key or "")


def matches_form(form_keys_raw: str | None, key: str) -> bool:
    """آیا یک ردیف الگو (سؤال/وضعیت تماس) متعلق به فرم key است؟

    ستون form_keys به‌صورت «tel,individual» ذخیره می‌شود تا یک سؤال/وضعیت
    مشترک بتواند هم‌زمان به چند فرم تعلق داشته باشد.
    """
    if not form_keys_raw:
        return False
    return key in [k.strip() for k in str(form_keys_raw).split(",") if k.strip()]

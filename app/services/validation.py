# -*- coding: utf-8 -*-
"""اعتبارسنجی سمت سرور داده‌های فرم نظرسنجی.

همه کنترل‌ها مطابق سند انجام می‌شود؛ اعتبارسنجی مرورگر فقط برای بازخورد
سریع است و به‌تنهایی کافی نیست (بخش ۵ سند).
"""
from __future__ import annotations

import datetime as dt
import re

from sqlalchemy import select

from ..constants import RATING_LABELS, RATING_LABEL_TO_SCORE, WORKSHOP_RATING_LABEL_TO_SCORE
from ..database import SessionLocal
from ..forms_registry import DEFAULT_FORM_KEY, FORM_KEYS, form_by_key
from ..models import ContactOption, County, Province, Question
from ..services.acute import validate_acute_data
from ..services.form_template import contacts_for_form, questions_for_form
from ..utils.jalali import gregorian_to_jalali, jalali_to_gregorian, parse_jalali_str
from ..utils.national_code import normalize_national_code

DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

PHONE_RE = re.compile(r"^09[0-9]{9}$")


def normalize_digits(value: str) -> str:
    return value.translate(DIGIT_MAP) if isinstance(value, str) else ""


def validate_survey_payload(db: SessionLocal, data: dict) -> tuple[dict, dict[str, str]]:
    """داده خام را بررسی و پاک‌سازی می‌کند؛ خروجی: (داده پاک، خطاها به تفکیک فیلد)."""
    errors: dict[str, str] = {}
    clean: dict = {}

    if not isinstance(data, dict):
        return clean, {"_": "داده ارسالی نامعتبر است."}

    # ── فرم مبدا (تلفنی / فردی / ...) ──
    raw_form = str(data.get("form_key") or "").strip()
    form = form_by_key(raw_form)
    if form is None:
        raw_form = DEFAULT_FORM_KEY
        form = form_by_key(raw_form)
    clean["form_key"] = form["key"]

    # ── نام و نام خانوادگی ──
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    if not first_name:
        errors["first_name"] = "نام را وارد کنید."
    elif len(first_name) < 2 or len(first_name) > 60:
        errors["first_name"] = "نام باید بین ۲ تا ۶۰ نویسه باشد."
    if not last_name:
        errors["last_name"] = "نام خانوادگی را وارد کنید."
    elif len(last_name) < 2 or len(last_name) > 60:
        errors["last_name"] = "نام خانوادگی باید بین ۲ تا ۶۰ نویسه باشد."
    clean["first_name"], clean["last_name"] = first_name, last_name

    # ── کد ملی ──
    raw_code = data.get("national_code") or ""
    code = normalize_national_code(raw_code)
    if code is None:
        errors["national_code"] = (
            "کد ملی معتبر نیست؛ فقط ارقام مجاز است و رقم کنترلی باید درست باشد."
        )
    clean["national_code"] = code or ""

    # ── شماره تماس ──
    phone = normalize_digits(str(data.get("phone") or "")).strip()
    if not PHONE_RE.fullmatch(phone):
        errors["phone"] = "شماره تماس باید به شکل ۱۱ رقمی و با ۰۹ آغاز شود."
    clean["phone"] = phone

    # ── استان و شهرستان ──
    province_id = data.get("province_id")
    county_id = data.get("county_id")
    try:
        province_id = int(province_id)
    except (TypeError, ValueError):
        province_id = None
    try:
        county_id = int(county_id)
    except (TypeError, ValueError):
        county_id = None

    province = db.get(Province, province_id) if province_id else None
    if province is None:
        errors["province_id"] = "استان را انتخاب کنید."
    county = db.get(County, county_id) if county_id else None
    if county is None:
        errors["county_id"] = "شهرستان را انتخاب کنید."
    elif province is not None and county.province_id != province.id:
        # ارتباط استان و شهرستان در بک‌اند نیز کنترل می‌شود
        errors["county_id"] = "شهرستان انتخاب‌شده با استان همخوان نیست."
    clean["province_id"] = province_id
    clean["county_id"] = county_id

    # ── تاریخ شمسی ──
    parsed = parse_jalali_str(str(data.get("survey_date") or ""))
    if parsed is None:
        errors["survey_date"] = (
            "تاریخ نامعتبر است؛ قالب درست مانند ۱۴۰۵/۰۸/۰۵ و مطابق تقویم شمسی باشد."
        )
        clean["survey_date"] = None
    else:
        jy, jm, jd = parsed
        gy, gm, gd = jalali_to_gregorian(jy, jm, jd)
        try:
            clean["survey_date"] = dt.date(gy, gm, gd)
            clean["survey_date_jalali"] = f"{jy:04d}/{jm:02d}/{jd:02d}"
        except ValueError:
            errors["survey_date"] = "تاریخ نامعتبر است."
            clean["survey_date"] = None

    # ── فیلدهای اختیاری فرم نمونه ──
    # مشاور / نوع خدمت / کارشناس نظارت و امضا: متن آزادِ کوتاه
    for key, max_len in (
        ("counselor", 120),
        ("service_type", 120),
        ("supervisor_name", 120),
        ("supervisor_signature", 255),
    ):
        val = str(data.get(key) or "").strip()
        if len(val) > max_len:
            errors[key] = "این فیلد طولانی‌تر از حد مجاز است."
        clean[key] = val

    # انتقادات و پیشنهادات — بخش مشترک همهٔ فرم‌ها (اختیاری، حداکثر ۲۰۰۰ نویسه).
    # رفع باگ نسخهٔ 1.13.0: این بلوک در بازآرایی نسخهٔ 1.11.0 به‌اشتباه حذف شده
    # بود و متنِ واردشده در فرم بی‌صدا از دست می‌رفت و صفحهٔ «انتقادات و
    # پیشنهادات» همیشه خالی می‌ماند.
    criticism = str(data.get("criticism") or "").strip()
    if len(criticism) > 2000:
        errors["criticism"] = "بخش انتقادات و پیشنهادات حداکثر ۲۰۰۰ نویسه است."
    clean["criticism"] = criticism

    # تاریخ دریافت خدمت: اختیاری؛ اگر وارد شد باید شمسی معتبر باشد
    raw_service_date = str(data.get("service_date") or "").strip()
    if raw_service_date:
        parsed_sd = parse_jalali_str(normalize_digits(raw_service_date))
        if parsed_sd is None:
            errors["service_date"] = (
                "تاریخ دریافت خدمت نامعتبر است؛ قالب درست مانند ۱۴۰۵/۰۵/۱۰ است."
            )
            clean["service_date"] = raw_service_date
        else:
            sy, sm, sdd = parsed_sd
            clean["service_date"] = f"{sy:04d}/{sm:02d}/{sdd:02d}"
    else:
        clean["service_date"] = ""

    # ── فرم موردی (مورد حاد حضوری): بدون جدول امتیاز و بدون وضعیت تماس ──
    # داده‌های اختصاصی در acute_data ذخیره می‌شود؛ ادامهٔ تابع برای
    # فرم‌های رضایت‌سنجی است (نسخهٔ 1.11.0)
    if form.get("kind") == "case":
        # گزینه‌های مجاز از جدول (قابل ویرایش از مدیریت الگو) — نسخهٔ 1.14.0
        from ..services.acute import acute_options_for

        acute_clean, acute_errors = validate_acute_data(
            data.get("acute_data") or {},
            risk_allowed=acute_options_for(db, "risk"),
            referral_allowed=acute_options_for(db, "referral"),
            # نسخهٔ 1.15.0: سطوح شدت و فوریت هم از مدیریت الگو می‌آید
            severity_allowed=acute_options_for(db, "severity"),
        )
        errors.update(acute_errors)
        clean["acute_data"] = acute_clean
        clean["contact_option_id"] = None
        clean["contact_requires_answers"] = False
        clean["answers"] = []
        clean["active_questions"] = []
        return clean, errors

    # ── فرم ارزشیابی کارگاه‌های آموزشی — نسخهٔ 1.20.0 ──
    # بدون نام/کد ملی/شمارهٔ مراجع (فرم نمونهٔ کارفرما چنین فیلدهایی ندارد)؛
    # چهار فیلد مشخصات کارگاه در extra_data (JSON) + ۱۵ سؤال الزامی چهارگزینه‌ای
    # + گزینه‌های اطلاع‌رسانی چندانتخابی + انتقادات اختیاری (مشترک)
    if form.get("kind") == "workshop":
        from ..services.workshop import validate_workshop_data

        # فرم کارگاه نام/کد ملی/شمارهٔ مراجع ندارد — خطاهای این فیلدها که در
        # اعتبارسنجی عمومی بالاتر جمع شده، اینجا حذف می‌شود
        for _k in ("first_name", "last_name", "national_code", "phone"):
            errors.pop(_k, None)
        w_clean, w_errors = validate_workshop_data(data.get("extra_data") or {})
        errors.update(w_errors)
        clean["extra_data"] = w_clean
        clean["contact_option_id"] = None
        clean["contact_requires_answers"] = True  # پاسخ همهٔ سؤال‌ها الزامی است
        clean["rating_map"] = WORKSHOP_RATING_LABEL_TO_SCORE
        # فیلدهای هویتی مراجع در این فرم نیستند — خالی ذخیره می‌شوند
        clean["first_name"] = ""
        clean["last_name"] = ""
        clean["national_code"] = ""
        clean["phone"] = ""
        clean["counselor"] = ""
        clean["service_type"] = ""
        clean["service_date"] = ""
        clean["strengths"] = ""
        clean["strengths_extra"] = ""
        clean["improvement"] = ""
        clean["improvement_extra"] = ""
        clean["supervisor_name"] = ""
        clean["supervisor_signature"] = ""
        clean["acute_data"] = None

        # پاسخ‌های جدول — فقط سؤال‌های همین فرم، مقیاس چهارگزینه‌ای کارگاه
        active_questions = questions_for_form(db, clean["form_key"])
        raw_answers = data.get("answers")
        if not isinstance(raw_answers, list):
            raw_answers = []
        by_qid: dict[int, dict] = {}
        answer_errors: dict[str, str] = {}
        for item in raw_answers:
            if not isinstance(item, dict):
                continue
            try:
                qid = int(item.get("question_id"))
            except (TypeError, ValueError):
                continue
            label = str(item.get("value") or "").strip()
            if qid not in {q.id for q in active_questions}:
                continue
            if label not in WORKSHOP_RATING_LABEL_TO_SCORE:
                answer_errors[f"answers.{qid}"] = "مقدار پاسخ باید یکی از گزینه‌های (عالی/خوب/متوسط/ضعیف) باشد."
                continue
            by_qid[qid] = {"question_id": qid, "value": label}
        missing = [q.id for q in active_questions if q.id not in by_qid]
        if missing and "answers" not in answer_errors:
            errors["answers"] = "برای همهٔ سؤال‌های ارزیابی یک گزینه (عالی/خوب/متوسط/ضعیف) انتخاب کنید."
        clean["answers"] = [by_qid[q.id] for q in active_questions if q.id in by_qid]
        clean["active_questions"] = active_questions
        errors.update(answer_errors)
        return clean, errors

    # ── وضعیت تماس — باید به همین فرم تعلق داشته باشد ──
    contact_id = data.get("contact_option_id")
    try:
        contact_id = int(contact_id)
    except (TypeError, ValueError):
        contact_id = None
    form_contacts = contacts_for_form(db, clean["form_key"])
    contact = next((c for c in form_contacts if c.id == contact_id), None)
    if contact is None:
        errors["contact_option_id"] = "وضعیت تماس را انتخاب کنید."
    clean["contact_option_id"] = contact.id if contact else None
    clean["contact_requires_answers"] = bool(contact.requires_answers) if contact else True

    # ── پاسخ‌های جدول نظرسنجی — فقط سؤال‌های همین فرم ──
    active_questions = questions_for_form(db, clean["form_key"])
    raw_answers = data.get("answers")
    if not isinstance(raw_answers, list):
        raw_answers = []

    by_qid: dict[int, dict] = {}
    answer_errors: dict[str, str] = {}
    for item in raw_answers:
        if not isinstance(item, dict):
            continue
        try:
            qid = int(item.get("question_id"))
        except (TypeError, ValueError):
            continue
        label = str(item.get("value") or "").strip()
        if qid not in {q.id for q in active_questions}:
            continue  # پرسش غیرفعال یا ناموجود نادیده گرفته می‌شود
        if label not in RATING_LABEL_TO_SCORE:
            answer_errors[f"answers.{qid}"] = "مقدار پاسخ باید یکی از گزینه‌های جدول باشد."
            continue
        by_qid[qid] = {"question_id": qid, "value": label}

    requires = clean["contact_requires_answers"]
    missing = [q.id for q in active_questions if q.id not in by_qid]
    if requires and missing:
        # پاسخ خالی بدون مجوز به «متوسط» یا گزینه دیگری تبدیل نمی‌شود؛ خطا گزارش می‌شود
        errors["answers"] = (
            "برای وضعیت تماس انتخاب‌شده، تکمیل همه سؤال‌های جدول الزامی است."
            if not answer_errors
            else errors.get("answers", "")
        )
    clean["answers"] = [by_qid[q.id] for q in active_questions if q.id in by_qid]
    clean["active_questions"] = active_questions

    errors.update(answer_errors)
    return clean, errors

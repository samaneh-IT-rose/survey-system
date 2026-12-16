# -*- coding: utf-8 -*-
"""ساخت زمینه مشترک قالب ورقه A4 (چاپ مرورگر و PDF سرور) — به تفکیک فرم."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import FORM_CODE, ORG_NAME
from ..forms_registry import DEFAULT_FORM_KEY, form_by_key
from ..models import Survey
from ..routers.api_surveys import serialize_survey
from ..services.form_template import questions_for_form
from ..utils.jalali import today_jalali_str


def build_sheet_context(db: Session, survey: Survey, *, interactive: bool) -> dict:
    record = serialize_survey(survey)
    form_key = survey.form_key or DEFAULT_FORM_KEY
    form = form_by_key(form_key)
    active_questions = questions_for_form(db, form_key)
    # تطبیق پاسخ‌ها: اول با شناسهٔ سؤال، و اگر رکورد قدیمی بود و سؤالش با
    # همگام‌سازی الگو شناسهٔ جدید گرفته بود، با متن سؤالِ ذخیره‌شده (snapshot)
    answers_by_qid: dict[int, str] = {}
    answers_by_text: dict[str, str] = {}
    for a in record["answers"]:
        answers_by_qid[a["question_id"]] = a["value"]
        if a.get("question_text"):
            answers_by_text[a["question_text"].strip()] = a["value"]
    from ..models import ContactOption
    from ..services.form_template import contacts_for_form

    contacts = contacts_for_form(db, form_key)

    # رکوردهای قدیمی پس از گذار الگو (مثلاً رکورد نسخهٔ تلفنی در سامانهٔ فرم فردی):
    # اگر متن سؤال‌های پاسخ‌داده‌شدهٔ رکورد در الگوی فعلی نیست، همان سؤال‌های
    # نسخهٔ خودِ رکورد (snapshot هنگام ثبت) رندر می‌شود تا چاپِ رکورد قدیمی
    # هم دقیقاً با تیک‌های واقعی‌اش دیده شود؛ رکوردهای جدید با الگوی فعال چاپ می‌شوند.
    answered_texts = {a["question_text"].strip() for a in record["answers"] if a.get("question_text")}
    active_texts = {q.text.strip() for q in active_questions}
    if record["answers"] and answered_texts and not answered_texts.issubset(active_texts):
        snapshot_questions: list[dict] = []
        seen: set[str] = set()
        for a in record["answers"]:
            t = (a.get("question_text") or "").strip()
            if t and t not in seen:
                seen.add(t)
                snapshot_questions.append({"id": a["question_id"], "text": t, "value": a["value"]})
        sheet_questions = snapshot_questions
    else:
        sheet_questions = [
            {
                "id": q.id,
                "text": q.text,
                "value": answers_by_qid.get(q.id) or answers_by_text.get(q.text.strip()),
            }
            for q in active_questions
        ]

    ctx = {
        "record": record,
        "questions": sheet_questions,
        "contact_options": [{"id": c.id, "text": c.text} for c in contacts],
        "interactive": interactive,
        "org_name": ORG_NAME,
        "form_title": form["title"] if form else form_title,
        # کد فرم سربرگ — هر فرم کد فایل نمونهٔ خودش (پیش‌فرض: کد قدیمی سامانه)
        "form_code": (form.get("form_code") if form else None) or FORM_CODE,
        "form_key": form_key,
        # برچسب بخش نقاط قوت — نام خدمت همان فرم (فرم تلفنی/گروهی)
        "strengths_label": (form.get("strengths_label") if form else None) or "نقاط قوت مشاوره تلفنی",
        "today": today_jalali_str(),
    }
    # متون قابل ویرایش نسخهٔ چاپ — از «مدیریت الگو» (نسخهٔ 1.15.0):
    # برچسب نام/امضای مسئول اجرایی و برچسب انتقادات و پیشنهادات
    from .form_texts import get_form_texts

    texts = get_form_texts(db, form_key)
    ctx["supervisor_name_label"] = texts.get("supervisor_name_label", "نام و نام خانوادگی مسئول اجرایی")
    ctx["supervisor_signature_label"] = texts.get("supervisor_signature_label", "امضای مسئول اجرایی")
    ctx["criticism_label"] = texts.get("criticism_label", "انتقادات و پیشنهادات")
    # فرم ارزشیابی کارگاه — دادهٔ اختصاصی + گزینه‌های سؤال اطلاع‌رسانی (1.20.0)
    if form_key == "workshop":
        from .workshop import INFO_SOURCE_OPTIONS, parse_workshop_data

        ctx["workshop"] = parse_workshop_data(getattr(survey, "extra_data", "") or "")
        ctx["info_options"] = INFO_SOURCE_OPTIONS
    # فرم مورد حاد — فهرست گزینه‌ها از جدول (قابل ویرایش از مدیریت الگو؛ 1.14.0)
    # برای نمای چاپ/PDF هم لازم است تا گزینه‌های فعلی دقیقاً روی برگه بیاید
    if form_key == "acute":
        from ..services.acute import acute_options_for

        ctx["risk_types"] = acute_options_for(db, "risk")
        ctx["referral_types"] = acute_options_for(db, "referral")
        # نسخهٔ 1.15.0: سطوح شدت و فوریت هم از جدول می‌آید
        ctx["severity_levels"] = acute_options_for(db, "severity")
        # برچسب فیلدهای متنی فرم حاد — از مدیریت الگو (1.15.0)
        from .form_texts import acute_labels

        ctx["acute_labels"] = acute_labels(db)
    return ctx

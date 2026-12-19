# -*- coding: utf-8 -*-
"""ذخیرهٔ مشترک رکورد نظرسنجی — یک نقطه برای ثبت وب و وب‌سرویس (نسخهٔ 1.21.0).

یافتهٔ بازبینی کامل سامانهٔ فرم: مسیر ثبت وب‌سرویس (api_v1) کپی قدیمی مسیر وب
بود؛ فرم کارگاه را با مقیاس امتیاز اشتباه ثبت می‌کرد (KeyError → ۵۰۰)، فیلدهای
اختیاری (انتقادات، مشاور، نقاط قوت و…) و دادهٔ اختصاصی کارگاه (extra_data) را
از دست می‌داد و کد پیگیری نمی‌ساخت. از این نسخه هر دو مسیر از همین تابع
استفاده می‌کنند تا رفتار ثبت همیشه یکسان بماند.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import RATING_LABEL_TO_SCORE
from ..models import Survey


def persist_new_survey(db: Session, clean: dict, created_by: int | None = None) -> Survey:
    """ساخت رکورد Survey از دادهٔ پاک‌شدهٔ validate_survey_payload + ذخیرهٔ کامل.

    شامل: همهٔ فیلدهای اختیاری فرم نمونه، انتقادات، دادهٔ اختصاصی مورد حاد
    (acute_data) و کارگاه (extra_data)، کد پیگیری یکتا و جدول پاسخ‌ها با
    مقیاس درست همان فرم (جدول نظرسنجی پنج‌گزینه‌ای / کارگاه چهارگزینه‌ای).
    """
    from sqlalchemy import delete as sa_delete

    from ..models import SurveyAnswer
    from ..services.acute import acute_data_to_json
    from ..services.tracking import generate_tracking_code
    from ..services.workshop import workshop_data_to_json

    acute_json = (
        acute_data_to_json(clean["acute_data"]) if clean.get("acute_data") is not None else ""
    )
    extra_json = workshop_data_to_json(clean["extra_data"]) if clean.get("extra_data") else ""

    survey = Survey(
        first_name=clean["first_name"],
        last_name=clean["last_name"],
        national_code=clean["national_code"],
        phone=clean["phone"],
        province_id=clean["province_id"],
        county_id=clean["county_id"],
        survey_date=clean["survey_date"],
        contact_option_id=clean["contact_option_id"],
        form_key=clean["form_key"],
        created_by=created_by,
        counselor=clean.get("counselor", ""),
        service_type=clean.get("service_type", ""),
        service_date=clean.get("service_date", ""),
        strengths=clean.get("strengths", ""),
        strengths_extra=clean.get("strengths_extra", ""),
        improvement=clean.get("improvement", ""),
        improvement_extra=clean.get("improvement_extra", ""),
        supervisor_name=clean.get("supervisor_name", ""),
        supervisor_signature=clean.get("supervisor_signature", ""),
        criticism=clean.get("criticism", ""),
        acute_data=acute_json,
        extra_data=extra_json,
    )
    db.add(survey)
    db.flush()
    # کد پیگیری یکتا و ثابت — نسخهٔ 1.20.0 (سفارش کارفرما)؛ برای هر دو مسیر ثبت
    survey.tracking_code = generate_tracking_code(db)
    db.flush()
    # حذف صریح پاسخ‌های قبلی و flush پیش از درج — جلوگیری از تداخل قید یکتا
    db.execute(sa_delete(SurveyAnswer).where(SurveyAnswer.survey_id == survey.id))
    db.flush()
    # مقیاس امتیاز به تفکیک فرم — فرم کارگاه چهارگزینه‌ای است (نسخهٔ 1.20.0)
    rating_map = clean.get("rating_map") or RATING_LABEL_TO_SCORE
    for item in clean["answers"]:
        question_text = next(
            (q.text for q in clean["active_questions"] if q.id == item["question_id"]),
            "",
        )
        db.add(
            SurveyAnswer(
                survey_id=survey.id,
                question_id=item["question_id"],
                question_text=question_text,
                value_label=item["value"],
                value_score=rating_map[item["value"]],
            )
        )
    db.flush()
    return survey

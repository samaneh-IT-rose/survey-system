# -*- coding: utf-8 -*-
"""تست مهاجرت نسخهٔ 1.16.0 — شبیه‌سازی دقیق دیتابیس سرور کاربر.

وضعیت سربر کاربر بعد از نسخهٔ 1.15.x:
  - ردیف سؤال‌های تلفنی بین tel/tel1605/navatel «مشترک» است
    (form_keys = "tel,tel1605,navatel") — فقط یک ردیف برای هر متن.
  - وضعیت‌های تماس مشترک بین tel/tel1605/navatel/group.
  - رکوردهای ثبت‌شده با پاسخ‌هایی که به همین ردیف‌های مشترک اشاره می‌کنند.
سپس ensure_form_templates نسخهٔ 1.16.0 اجرا می‌شود و بررسی می‌کنیم:
  ۱) هر فرم ردیف اختصاصی خودش را دارد (بدون هیچ ردیف چند-فرمی).
  ۲) نواتل دقیقاً ۶ سؤال دارد و «سهولت دسترسی به سامانه» و «نحوه پاسخگویی» ندارد.
  ۳) پاسخ‌های قدیمی به ردیف اختصاصی فرمِ همان رکورد منتقل شده‌اند.
  ۴) نمای چاپ رکوردهای قدیمی (snapshot) سالم است.
  ۵) داشبورد فرم ۱۶۰۵ پاسخ‌های قدیمی را می‌شمارد.
  ۶) اجرای دوباره (ری‌استارت) هیچ چیز را تغییر نمی‌دهد — idempotent.
"""
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DB = ROOT / "data" / "test_v1160_migrate.db"
if DB.exists():
    DB.unlink()
os.environ["SURVEY_DATABASE_URL"] = f"sqlite:///{DB.as_posix()}"

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.database import ensure_schema_updates, tag_legacy_rows  # noqa: E402
from app.services.form_template import ensure_form_templates  # noqa: E402
from app.seed_data.defaults import FORM_TEMPLATES, TEL_QUESTIONS  # noqa: E402

PASS = 0
FAIL = 0


def chk(name, expect, got):
    global PASS, FAIL
    if str(expect) == str(got):
        print(f"  PASS {name} ({got})")
        PASS += 1
    else:
        print(f"  FAIL {name} — انتظار {expect}، دریافت {got}")
        FAIL += 1


# ── استارت اول: ساخت الگو‌ها مثل نسخهٔ فعلی ──
Base.metadata.create_all(bind=engine)
ensure_schema_updates(engine)
tag_legacy_rows(engine)
with SessionLocal() as db:
    from app.services.geo import ensure_official_locations
    from app.services.form_access import ensure_form_access_rules

    ensure_official_locations(db)
    ensure_form_access_rules(db)
    ensure_form_templates(db)

# ── شبیه‌سازی وضعیت سرور کاربر: ادغام ردیف‌های مشترک ──
from sqlalchemy import select  # noqa: E402
from app.models import ContactOption, Question, Province, Survey, SurveyAnswer  # noqa: E402

with SessionLocal() as db:
    # ۱) سؤال‌های تلفنی: فقط یک ردیف برای هر متن با form_keys سه‌گانه
    tel_texts = {t.strip() for t in TEL_QUESTIONS}
    qs = list(db.scalars(select(Question)).all())
    by_text: dict[str, list[Question]] = {}
    for q in qs:
        by_text.setdefault(q.text.strip(), []).append(q)
    shared_ids = []
    for t in tel_texts:
        rows = sorted(by_text.get(t, []), key=lambda r: r.id)
        if len(rows) < 2:
            continue
        keep = rows[0]
        keep.form_keys = "tel,tel1605,navatel"
        shared_ids.append(keep.id)
        for extra in rows[1:]:
            db.delete(extra)
    # ۲) وضعیت‌های تماس مشترک بین tel/tel1605/navatel/group
    tel_contact_texts = {t.strip() for t, _ in FORM_TEMPLATES["tel1605"]["contacts"]}
    cs = list(db.scalars(select(ContactOption)).all())
    c_by_text: dict[str, list[ContactOption]] = {}
    for c in cs:
        c_by_text.setdefault(c.text.strip(), []).append(c)
    shared_c_ids = []
    for t in tel_contact_texts:
        rows = sorted(c_by_text.get(t, []), key=lambda r: r.id)
        if len(rows) < 2:
            continue
        keep = rows[0]
        keep.form_keys = "tel,tel1605,navatel,group"
        shared_c_ids.append(keep.id)
        for extra in rows[1:]:
            db.delete(extra)
    db.commit()
    chk("ردیف مشترک سؤال ساخته شد", 8, len(shared_ids))
    chk("ردیف مشترک وضعیت تماس ساخته شد", 4, len(shared_c_ids))

    # ۳) دو رکورد واقعی: یکی ۱۶۰۵ یکی نواتل — پاسخ‌ها روی ردیف‌های مشترک
    prov = db.scalars(select(Province)).first()
    shared_q = {q.text.strip(): q for q in db.scalars(select(Question)).all() if q.id in shared_ids}
    shared_c = {c.text.strip(): c for c in db.scalars(select(ContactOption)).all() if c.id in shared_c_ids}
    labels = ["خیلی زیاد", "زیاد", "متوسط", "کم", "خیلی کم"]

    def make_record(form_key, name, with_removed):
        s = Survey(
            first_name=name, last_name="تستی", national_code="0012345678",
            phone="09120000000", province_id=prov.id, county_id=prov.counties[0].id,
            survey_date=date(2026, 11, 20), form_key=form_key,
            contact_option_id=shared_c["پاسخ داد"].id,
        )
        db.add(s)
        db.flush()
        texts = list(TEL_QUESTIONS) if with_removed else [
            t for t in TEL_QUESTIONS if t not in ("سهولت دسترسی به سامانه", "نحوه پاسخگویی")
        ]
        for i, t in enumerate(texts):
            q = shared_q[t]
            db.add(SurveyAnswer(
                survey_id=s.id, question_id=q.id, question_text=t,
                value_label=labels[i % 5], value_score=5 - (i % 5),
            ))
        db.flush()
        return s

    rec1605 = make_record("tel1605", "کاربر۱۶۰۵", True)
    recnav = make_record("navatel", "کاربرنواتل", True)
    db.commit()
    old_1605_ids = {a.question_id for a in db.scalars(select(SurveyAnswer).where(SurveyAnswer.survey_id == rec1605.id)).all()}
    old_nav_ids = {a.question_id for a in db.scalars(select(SurveyAnswer).where(SurveyAnswer.survey_id == recnav.id)).all()}
    chk("پاسخ‌های رکورد ۱۶۰۵ روی ردیف مشترک", True, old_1605_ids.issubset(set(shared_ids)))

# ── اجرای مهاجرت 1.16.0 (همان کاری که استارت برنامه می‌کند) ──
import logging  # noqa: E402

logging.basicConfig(level=logging.WARNING)
with SessionLocal() as db:
    ensure_form_templates(db)

# ── بررسی‌ها ──
with SessionLocal() as db:
    qs = list(db.scalars(select(Question)).all())
    multi = [q for q in qs if len([k for k in (q.form_keys or "").split(",") if k.strip()]) > 1]
    chk("هیچ ردیف چند-فرمی باقی نمانده", 0, len(multi))

    def qs_of(key):
        return sorted(
            [q for q in qs if key in [k.strip() for k in (q.form_keys or "").split(",") if k.strip()]],
            key=lambda q: (q.display_order, q.id),
        )

    chk("۱۶۰۵: ۸ سؤال اختصاصی", 8, len([q for q in qs_of("tel1605") if q.form_keys == "tel1605"]))
    nav_texts = [q.text.strip() for q in qs_of("navatel") if q.form_keys == "navatel"]
    chk("نواتل: ۶ سؤال اختصاصی", 6, len(nav_texts))
    chk("نواتل: «سهولت دسترسی به سامانه» حذف شده", False, "سهولت دسترسی به سامانه" in nav_texts)
    chk("نواتل: «نحوه پاسخگویی» حذف شده", False, "نحوه پاسخگویی" in nav_texts)
    chk("تلفنی قدیمی: ۸ سؤال اختصاصی", 8, len([q for q in qs_of("tel") if q.form_keys == "tel"]))
    chk("فردی: ۹ سؤال اختصاصی", 9, len([q for q in qs_of("individual") if q.form_keys == "individual"]))
    chk("گروهی: ۶ سؤال اختصاصی", 6, len([q for q in qs_of("group") if q.form_keys == "group"]))

    cs = list(db.scalars(select(ContactOption)).all())
    c_multi = [c for c in cs if len([k for k in (c.form_keys or "").split(",") if k.strip()]) > 1]
    chk("وضعیت تماس: هیچ ردیف چند-فرمی", 0, len(c_multi))
    chk("وضعیت تماس ۱۶۰۵ اختصاصی", 4, len([c for c in cs if c.form_keys == "tel1605"]))

    # انتقال پاسخ‌ها
    from sqlalchemy import func  # noqa: E402

    q1605 = {q.id for q in qs_of("tel1605") if q.form_keys == "tel1605"}
    qnav = {q.id for q in qs_of("navatel") if q.form_keys == "navatel"}
    a1605 = {a.question_id for a in db.scalars(select(SurveyAnswer).where(SurveyAnswer.survey_id == rec1605.id)).all()}
    anav = {a.question_id for a in db.scalars(select(SurveyAnswer).where(SurveyAnswer.survey_id == recnav.id)).all()}
    chk("پاسخ‌های ۱۶۰۵ به ردیف اختصاصی ۱۶۰۵ منتقل شد", 8, len(a1605 & q1605))
    # پاسخ‌های نواتل: ۶ سؤال باقی‌مانده منتقل؛ ۲ سؤال حذف‌شده روی ردیف قدیمی بی‌برچسب می‌مانند
    chk("پاسخ‌های نواتل به ردیف اختصاصی نواتل منتقل شد", 6, len(anav & qnav))
    zombie_q = [q for q in qs if not (q.form_keys or "").strip()]
    chk("ردیف بی‌برچسب فقط برای ۲ سؤالِ دارای پاسخ مانده", 2, len(zombie_q))
    chk("ردیف بی‌برچسب همان دو سؤال حذف‌شدهٔ نواتل است", True,
        {q.text.strip() for q in zombie_q} == {"سهولت دسترسی به سامانه", "نحوه پاسخگویی"})

    # وضعیت تماس رکوردها به ردیف اختصاصی منتقل شده؟
    s1605 = db.get(Survey, rec1605.id)
    snav = db.get(Survey, recnav.id)
    c1605 = db.get(ContactOption, s1605.contact_option_id)
    cnav = db.get(ContactOption, snav.contact_option_id)
    chk("وضعیت تماس رکورد ۱۶۰۵ اختصاصی شد", "tel1605", c1605.form_keys)
    chk("وضعیت تماس رکورد نواتل اختصاصی شد", "navatel", cnav.form_keys)

    # snapshot رکورد قدیمی نواتل: ۸ پاسخ با متن اصلی
    anav_rows = db.scalars(select(SurveyAnswer).where(SurveyAnswer.survey_id == recnav.id)).all()
    texts = sorted(a.question_text.strip() for a in anav_rows)
    chk("snapshot رکورد قدیمی نواتل: ۸ متن", 8, len(texts))

    # نمای چاپ رکورد قدیمی نواتل — fallback snapshot
    from app.services.sheet import build_sheet_context  # noqa: E402

    ctx = build_sheet_context(db, snav, interactive=False)
    chk("نمای چاپ رکورد قدیمی نواتل: ۸ سؤال", 8, len(ctx["questions"]))

    # داشبورد فرم ۱۶۰۵: پاسخ‌های قدیمی شمرده می‌شوند
    from app.services.dashboard import build_dashboard  # noqa: E402

    dash = build_dashboard(db, form="tel1605")
    chk("داشبورد ۱۶۰۵: ۸ سؤال", 8, len(dash["by_question"]))
    first = [row for row in dash["by_question"] if row["text"] == "سهولت دسترسی به سامانه"]
    chk("داشبورد ۱۶۰۵: «سهولت دسترسی» پاسخ قدیمی دارد", 1, sum(first[0]["counts"].values()) if first else 0)

# ── idempotent: اجرای دوباره هیچ چیز را تغییر نمی‌دهد ──
with SessionLocal() as db:
    before_q = db.scalar(select(func.count()).select_from(Question))
    before_c = db.scalar(select(func.count()).select_from(ContactOption))
    before_a = db.scalar(select(func.count()).select_from(SurveyAnswer))
    ensure_form_templates(db)
    after_q = db.scalar(select(func.count()).select_from(Question))
    after_c = db.scalar(select(func.count()).select_from(ContactOption))
    after_a = db.scalar(select(func.count()).select_from(SurveyAnswer))
    chk("idempotent: تعداد سؤال‌ها ثابت", before_q, after_q)
    chk("idempotent: تعداد وضعیت‌های تماس ثابت", before_c, after_c)
    chk("idempotent: تعداد پاسخ‌ها ثابت", before_a, after_a)

print(f"\n== migration tests: {PASS} PASS, {FAIL} FAIL ==")
sys.exit(1 if FAIL else 0)

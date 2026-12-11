# -*- coding: utf-8 -*-
"""الگوی هر فرم — سؤال‌ها و وضعیت‌های تماس به تفکیک فرم + همگام‌سازی با فایل نمونه.

نسخهٔ 1.16.0 — «الگوی مستقل هر فرم»:
هر فرم برای هر سؤال/وضعیت تماس رسمیِ خودش یک «ردیف اختصاصی» (form_keys فقط
همان کلید) دارد. تا نسخهٔ قبل ردیف‌های متن‌های مشترک (مثل فرم تلفنی) بین
tel/tel1605/navatel «مشترک» بودند و ویرایش/حذف در یک فرم، فرم‌های دیگر را هم
تغییر می‌داد. اکنون:

  - ویرایش/حذف/افزودن در هر فرم فقط همان فرم را تغییر می‌دهد.
  - ردیف‌های مشترک قدیمی هنگام استارت تفکیک می‌شوند؛ پاسخ‌های ثبت‌شدهٔ آن‌ها
    به ردیف اختصاصیِ فرمِ همان رکورد منتقل می‌شود (شناسهٔ سؤال عوض می‌شود ولی
    متن snapshot پاسخ‌ها دست‌نخورده می‌ماند — داشبورد و خروجی‌ها سالم می‌مانند).
  - ردیف رسمیِ «کاملاً غایب» ساخته می‌شود (نصب تازه و سؤال‌های رسمی جدید)؛
    تنظیمات مدیر (متن، فعال/غیرفعال، ترتیب) هرگز بازنویسی نمی‌شود و متن‌های
    «سنگ‌قبر»شده هرگز بازسازی نمی‌شوند.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..forms_registry import FORM_KEYS, matches_form
from ..models import ContactOption, Question
from ..seed_data.defaults import FORM_TEMPLATES, GROUP_CONTACTS_REMOVE


def questions_for_form(db: Session, key: str, *, active_only: bool = True) -> list[Question]:
    """سؤال‌های یک فرم — به ترتیب الگوی رسمی همان فرم."""
    tpl = FORM_TEMPLATES.get(key, {})
    order_index = {t.strip(): i for i, t in enumerate(tpl.get("questions", []), start=1)}
    rows = [
        q for q in db.scalars(
            select(Question).order_by(Question.display_order, Question.id)
        ).all()
        if matches_form(q.form_keys, key) and (q.is_active or not active_only)
    ]
    rows.sort(key=lambda q: (q.display_order, order_index.get(q.text.strip(), 9000), q.id))
    return rows


def contacts_for_form(db: Session, key: str, *, active_only: bool = True) -> list[ContactOption]:
    """وضعیت‌های تماس یک فرم — به ترتیب الگوی رسمی همان فرم."""
    tpl = FORM_TEMPLATES.get(key, {})
    order_index = {t.strip(): i for i, (t, _) in enumerate(tpl.get("contacts", []), start=1)}
    rows = [
        c for c in db.scalars(
            select(ContactOption).order_by(ContactOption.display_order, ContactOption.id)
        ).all()
        if matches_form(c.form_keys, key) and (c.is_active or not active_only)
    ]
    rows.sort(key=lambda c: (c.display_order, order_index.get(c.text.strip(), 9000), c.id))
    return rows


def _split_keys(form_keys: str | None) -> list[str]:
    return [k.strip() for k in (form_keys or "").split(",") if k.strip()]


def ensure_form_templates(db: Session) -> None:
    """اطمینان از الگوی رسمی مستقل همهٔ فرم‌ها در شروع برنامه — نسخهٔ 1.16.0.

    مراحل (همه idempotent و در یک اجرا کامل):
    ۱) تفکیک ردیف‌های مشترک قدیمی: برچسب‌های رسمی از ردیف‌های چند-فرمی
       برداشته می‌شود چون از این پس هر فرم باید ردیف اختصاصی خودش را داشته باشد.
    ۲) ساخت ردیف اختصاصیِ هر (فرم، سؤال/وضعیت رسمیِ) غایب — با احترام به سنگ‌قبرها.
    ۳) انتقال پاسخ‌های ثبت‌شده و وضعیت تماس رکوردها به ردیف اختصاصی فرمِ خودشان
       (متن snapshot حفظ می‌شود؛ آمار داشبورد دقیق می‌ماند).
    ۴) حذف ردیف‌های بی‌برچسبِ بدون هیچ مرجع (زائد).
    ۵) مهاجرت‌های قدیمی: حذف برچسب «group» از «تماس مجدد» و … .
    """
    from .tombstones import tombstone_keys

    dead = tombstone_keys(db)

    # ── ۱) تفکیک ردیف‌های مشترک قدیمی ──
    # هر ردیفی که به چند فرم برچسب خورده، همهٔ برچسب‌هایش برداشته می‌شود تا
    # در هیچ فرمی نشان داده نشود؛ سپس مرحلهٔ ۲ ردیف اختصاصی هر فرم را می‌سازد
    # و مرحلهٔ ۳ پاسخ‌های این ردیف‌ها را به ردیف اختصاصی فرمِ خودشان منتقل و
    # مرحلهٔ ۴ آن‌ها را حذف می‌کند (اگر دیگر مرجعی نداشته باشند).
    all_questions = list(db.scalars(select(Question)).all())
    all_contacts = list(db.scalars(select(ContactOption)).all())
    for q in all_questions:
        if len(_split_keys(q.form_keys)) > 1:
            q.form_keys = ""
    for c in all_contacts:
        if len(_split_keys(c.form_keys)) > 1:
            c.form_keys = ""
    db.flush()

    # ── ۲) ساخت ردیف اختصاصیِ غایب ──
    for key in FORM_KEYS:
        tpl = FORM_TEMPLATES.get(key)
        if not tpl:
            continue
        for order, text in enumerate(tpl["questions"], start=1):
            t = text.strip()
            if ("q", t) in dead:
                # حذف/ویرایش‌شده توسط مدیر — نباید بازسازی شود
                continue
            already = any(matches_form(q.form_keys, key) and q.text.strip() == t for q in all_questions)
            if not already:
                q = Question(text=text, display_order=order, is_active=True, form_keys=key)
                db.add(q)
                db.flush()
                all_questions.append(q)
        for order, (text, _requires) in enumerate(tpl["contacts"], start=1):
            t = text.strip()
            if ("c", t) in dead:
                continue
            already = any(matches_form(c.form_keys, key) and c.text.strip() == t for c in all_contacts)
            if not already:
                c = ContactOption(
                    text=text,
                    display_order=order,
                    is_active=True,
                    requires_answers=_requires,
                    form_keys=key,
                )
                db.add(c)
                db.flush()
                all_contacts.append(c)
    db.flush()

    # ── ۳) انتقال پاسخ‌ها/وضعیت تماس رکوردها به ردیف اختصاصی فرم خودشان ──
    dedicated_q: dict[tuple[str, str], Question] = {}
    for q in db.scalars(select(Question).order_by(Question.id)).all():
        keys = _split_keys(q.form_keys)
        if len(keys) == 1:
            dedicated_q.setdefault((keys[0], q.text.strip()), q)
    dedicated_c: dict[tuple[str, str], ContactOption] = {}
    for c in db.scalars(select(ContactOption).order_by(ContactOption.id)).all():
        keys = _split_keys(c.form_keys)
        if len(keys) == 1:
            dedicated_c.setdefault((keys[0], c.text.strip()), c)

    from ..models import Survey, SurveyAnswer

    survey_rows = list(db.scalars(select(Survey)).all())
    contact_move = 0
    for s in survey_rows:
        if not s.contact_option_id:
            continue
        c0 = next((c for c in all_contacts if c.id == s.contact_option_id), None)
        if c0 is None:
            continue
        target = dedicated_c.get(((s.form_key or "").strip(), c0.text.strip()))
        if target is not None and target.id != s.contact_option_id:
            s.contact_option_id = target.id
            contact_move += 1
    db.flush()

    answer_move = 0
    answer_drops = 0
    existing_pairs: set[tuple[int, int]] = set(
        db.execute(select(SurveyAnswer.survey_id, SurveyAnswer.question_id)).all()
    )
    survey_form_by_id: dict[int, str] = {s.id: (s.form_key or "") for s in survey_rows}
    for a in db.scalars(select(SurveyAnswer)).all():
        s_form = survey_form_by_id.get(a.survey_id, "")
        t = (a.question_text or "").strip()
        target = dedicated_q.get((s_form.strip(), t))
        if target is None or target.id == a.question_id:
            continue
        if (a.survey_id, target.id) in existing_pairs:
            # پاسخ تکراری برای همین سؤال در این رکورد — ردیف زائد حذف شود
            db.delete(a)
            answer_drops += 1
        else:
            a.question_id = target.id
            existing_pairs.add((a.survey_id, target.id))
            answer_move += 1
    db.flush()

    # ── ۴) حذف ردیف‌های بی‌برچسبِ بدون مرجع ──
    used_qids = set(db.scalars(select(SurveyAnswer.question_id)).all())
    removed_q = removed_c = 0
    for q in db.scalars(select(Question)).all():
        if not _split_keys(q.form_keys) and q.id not in used_qids:
            db.delete(q)
            removed_q += 1
    used_cids = {
        row for row in db.scalars(select(Survey.contact_option_id)).all() if row
    }
    for c in db.scalars(select(ContactOption)).all():
        if not _split_keys(c.form_keys) and c.id not in used_cids:
            db.delete(c)
            removed_c += 1
    db.flush()

    # ── ۵) مهاجرت‌های قدیمی ──
    # وضعیت‌های تماس فرم گروهی عین فرم تلفنی شد؛ برچسب «group» از وضعیت‌های
    # حذف‌شده (مثل «تماس مجدد» مخصوص فرم فردی) برداشته می‌شود — idempotent
    for text in GROUP_CONTACTS_REMOVE:
        for c in db.scalars(select(ContactOption).where(ContactOption.text == text)).all():
            keys = _split_keys(c.form_keys)
            if "group" in keys:
                c.form_keys = ",".join([k for k in keys if k != "group"])
                db.flush()

    # بازمانده‌های بی‌برچسب با متن ناشناخته → غیرفعال (رفتار همگام‌سازی قبلی)
    known_texts: set[str] = set()
    for tpl in FORM_TEMPLATES.values():
        known_texts.update(t.strip() for t in tpl["questions"])
        known_texts.update(t.strip() for t, _ in tpl["contacts"])
    for q in db.scalars(select(Question).where(Question.form_keys == "")).all():
        if q.text.strip() not in known_texts and q.is_active:
            q.is_active = False
    db.commit()

    if answer_move or contact_move or removed_q or removed_c or answer_drops:
        import logging

        logging.getLogger("survey.migrate").warning(
            "ensure_form_templates(1.16.0): %s answer(s) re-pointed, %s contact ref(s) moved, "
            "%s duplicate answer(s) dropped, %s question row(s) + %s contact row(s) removed",
            answer_move, contact_move, answer_drops, removed_q, removed_c,
        )

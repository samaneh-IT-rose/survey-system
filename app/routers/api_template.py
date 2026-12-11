# -*- coding: utf-8 -*-
"""API مدیریت الگوی فرم — ویرایش متن پرسش‌ها و وضعیت‌های تماس (بخش ۸ سند).

از نسخهٔ 1.4.0 الگو به تفکیک فرم مدیریت می‌شود: همهٔ مسیرها پارامتر
«form» (کلید فرم) می‌گیرند و فقط ردیف‌های همان فرم را نشان می‌دهند/تغییر می‌دهند.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import api_admin, api_require_perm
from ..constants import PERM_VIEW
from ..database import get_db
from ..forms_registry import form_by_key
from ..models import AcuteOption, ContactOption, Question, User
from ..services.form_template import contacts_for_form, questions_for_form
from ..services.tombstones import tombstone_add, tombstone_clear
from ..utils.activity import log_activity

# توجه: گارد «مدیر سامانه» فقط روی نقاط نوشتن (POST/PATCH) است؛ نقاط خواندن
# با مجوز «مشاهده» باز هستند تا فیلترهای آرشیو/داشبورد برای کاربران غیرمدیر هم کار کند.
router = APIRouter(prefix="/api/template", tags=["template"])


def _form_or_404(form: str | None) -> str:
    f = form_by_key(form or "")
    if f is None:
        raise HTTPException(422, detail={"message": "کلید فرم معتبر نیست."})
    return f["key"]


def serialize_question(q: Question) -> dict:
    return {"id": q.id, "text": q.text, "display_order": q.display_order, "is_active": q.is_active, "form_keys": q.form_keys or ""}


def serialize_contact(c: ContactOption) -> dict:
    return {
        "id": c.id,
        "text": c.text,
        "display_order": c.display_order,
        "is_active": c.is_active,
        "requires_answers": c.requires_answers,
        "form_keys": c.form_keys or "",
    }


@router.get("/questions")
def list_questions(
    form: str | None = None,
    user: User = Depends(api_require_perm(PERM_VIEW)),
    db: Session = Depends(get_db),
):
    key = _form_or_404(form)
    # همهٔ ردیف‌های فرم (فعال و غیرفعال) برای مدیریت الگو
    rows = questions_for_form(db, key, active_only=False)
    return [serialize_question(q) for q in rows]


@router.post("/questions")
def create_question(payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    key = _form_or_404(payload.get("form"))
    text = str(payload.get("text") or "").strip()
    if not (2 <= len(text) <= 300):
        raise HTTPException(422, detail={"message": "متن سؤال باید بین ۲ تا ۳۰۰ نویسه باشد."})
    actives = questions_for_form(db, key)
    q = Question(text=text, display_order=int(len(actives) + 1), is_active=True, form_keys=key)
    db.add(q)
    # اگر این متن قبلاً حذف شده بود و مدیر عمداً برگردانده — سنگ‌قبر پاک شود
    tombstone_clear(db, "q", text)
    db.commit()
    log_activity(db, request, user, "template_question_create", f"سؤال {q.id} (فرم {key}): {text[:80]}")
    db.refresh(q)
    return serialize_question(q)


@router.delete("/questions/{qid}")
def delete_question(qid: int, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    """حذف واقعی سؤال — نسخهٔ 1.15.0 (به‌علاوهٔ فعال/غیرفعال قبلی).

    اگر سؤال در رکوردهای ثبت‌شده پاسخ داشته باشد حذف نمی‌شود (پاسخ‌های
    قدیمی بی‌سرنشین نمی‌مانند) و پیام راهنما برمی‌گردد؛ سؤال بدون پاسخ
    کامل حذف می‌شود.
    """
    q = db.get(Question, qid)
    if q is None:
        raise HTTPException(404, detail={"message": "سؤال یافت نشد."})
    from ..models import SurveyAnswer

    used = db.scalar(select(func.count()).select_from(SurveyAnswer).where(SurveyAnswer.question_id == qid)) or 0
    if used:
        raise HTTPException(
            422,
            detail={"message": f"این سؤال در {used} پاسخ ثبت‌شده استفاده شده و قابل حذف نیست — می‌توانید آن را غیرفعال کنید تا فقط از فرم‌های جدید حذف شود."},
        )
    text = q.text
    db.delete(q)
    # سنگ‌قبر — تا همگام‌سازی استارت/آپدیت این متن رسمی را دوباره نسازد (1.15.1)
    tombstone_add(db, "q", text)
    db.commit()
    log_activity(db, request, user, "template_question_delete", f"حذف سؤال {qid}: {text[:80]}")
    return {"message": "سؤال حذف شد."}


@router.patch("/questions/{qid}")
def update_question(qid: int, payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if q is None:
        raise HTTPException(404, detail={"message": "سؤال یافت نشد."})
    old_text = q.text
    if "text" in payload:
        text = str(payload.get("text") or "").strip()
        if not (2 <= len(text) <= 300):
            raise HTTPException(422, detail={"message": "متن سؤال باید بین ۲ تا ۳۰۰ نویسه باشد."})
        q.text = text
    if "is_active" in payload:
        q.is_active = bool(payload["is_active"])
    if "display_order" in payload:
        try:
            q.display_order = int(payload["display_order"])
        except (TypeError, ValueError):
            pass
    # نسخهٔ 1.15.1 — متن قدیمی سنگ‌قبر شود تا بازسازی نشود؛ متن جدید اگر
    # قبلاً حذف شده بود و مدیر عمداً به آن برگشته، سنگ‌قبرش پاک شود.
    if q.text != old_text:
        tombstone_add(db, "q", old_text)
        tombstone_clear(db, "q", q.text)
    db.commit()
    log_activity(db, request, user, "template_question_update", f"سؤال {qid}")
    db.refresh(q)
    return serialize_question(q)


@router.post("/questions/{qid}/move")
def move_question(qid: int, payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    form = payload.get("form")
    direction = payload.get("direction")
    if not form:
        # سازگاری: اگر فرم ارسال نشده بود از برچسب خود ردیف می‌خوانیم
        q0 = db.get(Question, qid)
        form = (q0.form_keys.split(",")[0] if q0 and q0.form_keys else "tel") if q0 else None
        key = _form_or_404(form) if form else None
    else:
        key = _form_or_404(form)
    rows = list(questions_for_form(db, key))
    idx = next((i for i, r in enumerate(rows) if r.id == qid), None)
    if idx is None:
        raise HTTPException(404, detail={"message": "سؤال در این فرم یافت نشد."})
    swap = idx - 1 if direction == "up" else idx + 1
    if 0 <= swap < len(rows):
        rows[idx], rows[swap] = rows[swap], rows[idx]
        for i, r in enumerate(rows):
            r.display_order = i + 1
        db.commit()
        log_activity(db, request, user, "template_question_update", f"جابه‌جایی سؤال {qid}")
    return {"message": "ترتیب به‌روزرسانی شد."}


@router.post("/questions/bulk")
def bulk_questions(payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    """جای‌گذاری گروهی متن سؤال‌های یک فرم — شناسه‌های ثابت می‌مانند تا پاسخ‌های
    قدیمی سالم بمانند؛ کمتر → غیرفعال، بیشتر → سؤال جدید همان فرم."""
    key = _form_or_404(payload.get("form"))
    raw = payload.get("texts")
    if not isinstance(raw, list):
        raise HTTPException(422, detail={"message": "فهرست متن‌ها ارسال نشده است."})
    texts: list[str] = []
    for item in raw:
        t = str(item or "").strip()
        if not t:
            continue
        if not (2 <= len(t) <= 300):
            raise HTTPException(422, detail={"message": "هر سؤال باید بین ۲ تا ۳۰۰ نویسه باشد: " + t[:60]})
        texts.append(t)
    if not texts:
        raise HTTPException(422, detail={"message": "حداقل یک سؤال لازم است."})
    if len(texts) > 40:
        raise HTTPException(422, detail={"message": "حداکثر ۴۰ سؤال پذیرفته می‌شود."})

    existing = list(questions_for_form(db, key))
    for i, text in enumerate(texts):
        if i < len(existing):
            if existing[i].text != text:
                # متن قدیمی این ردیف سنگ‌قبر شود تا بازسازی نشود (1.15.1)
                tombstone_add(db, "q", existing[i].text)
            existing[i].text = text
            existing[i].is_active = True
        else:
            db.add(Question(text=text, display_order=1000 + i, is_active=True, form_keys=key))
    for t in texts:
        tombstone_clear(db, "q", t)
    for extra in existing[len(texts):]:
        extra.is_active = False
        # ردیف‌هایی که مدیر عمداً از جای‌گذاری گروهی حذف کرده — دیگر بازسازی نشوند
        tombstone_add(db, "q", extra.text)
    db.flush()

    for i, q in enumerate(questions_for_form(db, key), start=1):
        q.display_order = i
    db.commit()
    log_activity(db, request, user, "template_question_bulk", f"جای‌گذاری گروهی {len(texts)} سؤال (فرم {key})")
    rows = questions_for_form(db, key, active_only=False)
    return {"replaced": len(texts), "questions": [serialize_question(q) for q in rows]}


@router.get("/contact-options")
def list_contacts(
    form: str | None = None,
    user: User = Depends(api_require_perm(PERM_VIEW)),
    db: Session = Depends(get_db),
):
    # بدون فرم (مثلاً برای فیلتر آرشیو): همهٔ وضعیت‌های فعال همهٔ فرم‌ها بدون تکرار
    if not form:
        rows = db.scalars(
            select(ContactOption)
            .where(ContactOption.is_active.is_(True))
            .order_by(ContactOption.display_order, ContactOption.id)
        ).all()
        seen: set[str] = set()
        out = []
        for c in rows:
            if c.text in seen:
                continue
            seen.add(c.text)
            out.append(serialize_contact(c))
        return out
    key = _form_or_404(form)
    rows = contacts_for_form(db, key, active_only=False)
    return [serialize_contact(c) for c in rows]


@router.post("/contact-options")
def create_contact(payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    key = _form_or_404(payload.get("form"))
    text = str(payload.get("text") or "").strip()
    if not (2 <= len(text) <= 300):
        raise HTTPException(422, detail={"message": "متن وضعیت تماس باید بین ۲ تا ۳۰۰ نویسه باشد."})
    c = ContactOption(
        text=text,
        requires_answers=bool(payload.get("requires_answers", True)),
        display_order=999,
        form_keys=key,
    )
    db.add(c)
    tombstone_clear(db, "c", text)
    db.commit()
    log_activity(db, request, user, "template_contact_update", f"افزودن وضعیت تماس (فرم {key}): {text[:80]}")
    db.refresh(c)
    return serialize_contact(c)


@router.patch("/contact-options/{cid}")
def update_contact(cid: int, payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    c = db.get(ContactOption, cid)
    if c is None:
        raise HTTPException(404, detail={"message": "وضعیت تماس یافت نشد."})
    old_text = c.text
    if "text" in payload:
        text = str(payload.get("text") or "").strip()
        if not (2 <= len(text) <= 300):
            raise HTTPException(422, detail={"message": "متن وضعیت تماس باید بین ۲ تا ۳۰۰ نویسه باشد."})
        c.text = text
    if "is_active" in payload:
        c.is_active = bool(payload["is_active"])
    if "requires_answers" in payload:
        c.requires_answers = bool(payload["requires_answers"])
    if c.text != old_text:
        tombstone_add(db, "c", old_text)
        tombstone_clear(db, "c", c.text)
    db.commit()
    log_activity(db, request, user, "template_contact_update", f"وضعیت تماس {cid}")
    db.refresh(c)
    return serialize_contact(c)


@router.delete("/contact-options/{cid}")
def delete_contact(cid: int, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    """حذف واقعی وضعیت تماس — نسخهٔ 1.15.0.

    اگر رکوردی به این وضعیت وصل باشد حذف نمی‌شود و پیام راهنما برمی‌گردد.
    """
    c = db.get(ContactOption, cid)
    if c is None:
        raise HTTPException(404, detail={"message": "وضعیت تماس یافت نشد."})
    from ..models import Survey

    used = db.scalar(select(func.count()).select_from(Survey).where(Survey.contact_option_id == cid)) or 0
    if used:
        raise HTTPException(
            422,
            detail={"message": f"این وضعیت تماس در {used} رکورد ثبت‌شده استفاده شده و قابل حذف نیست — می‌توانید آن را غیرفعال کنید."},
        )
    text = c.text
    db.delete(c)
    # سنگ‌قبر — تا همگام‌سازی این متن رسمی را دوباره نسازد (1.15.1)
    tombstone_add(db, "c", text)
    db.commit()
    log_activity(db, request, user, "template_contact_delete", f"حذف وضعیت تماس {cid}: {text[:80]}")
    return {"message": "وضعیت تماس حذف شد."}


@router.post("/contact-options/bulk")
def bulk_contacts(payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    """جای‌گذاری گروهی وضعیت‌های تماس یک فرم — مثل سؤال‌ها؛ شناسه‌های ثابت می‌مانند."""
    key = _form_or_404(payload.get("form"))
    raw = payload.get("texts")
    if not isinstance(raw, list):
        raise HTTPException(422, detail={"message": "فهرست متن‌ها ارسال نشده است."})
    texts: list[str] = []
    for item in raw:
        t = str(item or "").strip()
        if not t:
            continue
        if not (2 <= len(t) <= 300):
            raise HTTPException(422, detail={"message": "هر وضعیت تماس باید بین ۲ تا ۳۰۰ نویسه باشد: " + t[:60]})
        texts.append(t)
    if not texts:
        raise HTTPException(422, detail={"message": "حداقل یک وضعیت تماس لازم است."})
    if len(texts) > 40:
        raise HTTPException(422, detail={"message": "حداکثر ۴۰ وضعیت تماس پذیرفته می‌شود."})
    flags = payload.get("requires_answers")
    flags = flags if isinstance(flags, list) else []

    existing = list(contacts_for_form(db, key))
    for i, text in enumerate(texts):
        if i < len(existing):
            if existing[i].text != text:
                tombstone_add(db, "c", existing[i].text)
            existing[i].text = text
            existing[i].is_active = True
            if i < len(flags):
                existing[i].requires_answers = bool(flags[i])
        else:
            db.add(ContactOption(
                text=text,
                requires_answers=bool(flags[i]) if i < len(flags) else False,
                display_order=1000 + i,
                form_keys=key,
            ))
    for t in texts:
        tombstone_clear(db, "c", t)
    for extra in existing[len(texts):]:
        extra.is_active = False
        tombstone_add(db, "c", extra.text)
    db.flush()

    for i, c in enumerate(contacts_for_form(db, key), start=1):
        c.display_order = i
    db.commit()
    log_activity(db, request, user, "template_contact_bulk", f"جای‌گذاری گروهی {len(texts)} وضعیت تماس (فرم {key})")
    rows = contacts_for_form(db, key, active_only=False)
    return {"replaced": len(texts), "contact_options": [serialize_contact(c) for c in rows]}


@router.post("/contact-options/{cid}/move")
def move_contact(cid: int, payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    form = payload.get("form")
    direction = payload.get("direction")
    if not form:
        c0 = db.get(ContactOption, cid)
        form = (c0.form_keys.split(",")[0] if c0 and c0.form_keys else "tel") if c0 else None
        key = _form_or_404(form) if form else None
    else:
        key = _form_or_404(form)
    rows = list(contacts_for_form(db, key))
    idx = next((i for i, r in enumerate(rows) if r.id == cid), None)
    if idx is None:
        raise HTTPException(404, detail={"message": "وضعیت تماس در این فرم یافت نشد."})
    swap = idx - 1 if direction == "up" else idx + 1
    if 0 <= swap < len(rows):
        rows[idx], rows[swap] = rows[swap], rows[idx]
        for i, r in enumerate(rows):
            r.display_order = i + 1
        db.commit()
        log_activity(db, request, user, "template_contact_update", f"جابه‌جایی وضعیت تماس {cid}")
    return {"message": "ترتیب به‌روزرسانی شد."}


# ═══════════ گزینه‌های فرم مورد حاد — نوع خطر / نوع ارجاع (نسخهٔ 1.14.0) ═══════════
# مثل سؤال‌ها از «مدیریت الگو» مدیریت می‌شوند: افزودن، ویرایش متن،
# فعال/غیرفعال و جابه‌جایی ترتیب. گزینهٔ «سایر» همیشه ثابت است و اینجا نیست.


def _acute_kind_or_422(kind: str | None) -> str:
    # نسخهٔ 1.15.0: «شدت و فوریت» هم مثل نوع خطر/نوع ارجاع قابل مدیریت است
    if kind not in ("risk", "referral", "severity"):
        raise HTTPException(422, detail={"message": "نوع فهرست باید risk، referral یا severity باشد."})
    return kind


def serialize_acute_option(o: AcuteOption) -> dict:
    return {"id": o.id, "kind": o.kind, "text": o.text, "display_order": o.display_order, "is_active": o.is_active}


@router.get("/acute-options")
def list_acute_options(
    kind: str = "risk",
    user: User = Depends(api_require_perm(PERM_VIEW)),
    db: Session = Depends(get_db),
):
    """فهرست گزینه‌های فرم حاد (فعال و غیرفعال) — برای مدیریت الگو."""
    k = _acute_kind_or_422(kind)
    from ..services.acute import acute_options_for

    texts = acute_options_for(db, k, active_only=False)
    rows = db.scalars(
        select(AcuteOption).where(AcuteOption.kind == k).order_by(AcuteOption.display_order, AcuteOption.id)
    ).all()
    return [serialize_acute_option(o) for o in rows] or [{"id": 0, "kind": k, "text": t, "display_order": i, "is_active": True} for i, t in enumerate(texts, 1)]


@router.post("/acute-options")
def create_acute_option(payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    k = _acute_kind_or_422(payload.get("kind"))
    text = str(payload.get("text") or "").strip()
    if len(text) < 2:
        raise HTTPException(422, detail={"message": "متن گزینه باید حداقل ۲ نویسه باشد."})
    if text == "سایر":
        raise HTTPException(422, detail={"message": "گزینهٔ «سایر» همیشه هست و نباید دوباره اضافه شود."})
    dup = db.scalar(select(AcuteOption).where(AcuteOption.kind == k, AcuteOption.text == text))
    if dup:
        raise HTTPException(422, detail={"message": "این گزینه از قبل ثبت شده است."})
    from ..services.acute import acute_options_for

    order = len(acute_options_for(db, k, active_only=False)) + 1
    o = AcuteOption(kind=k, text=text, display_order=order, is_active=True)
    db.add(o)
    tombstone_clear(db, k, text)
    db.commit()
    db.refresh(o)
    log_activity(db, request, user, "template_acute_create", f"افزودن گزینهٔ فرم حاد ({k}): {text}")
    return serialize_acute_option(o)


@router.patch("/acute-options/{oid}")
def update_acute_option(oid: int, payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    o = db.get(AcuteOption, oid)
    if o is None:
        raise HTTPException(404, detail={"message": "گزینه یافت نشد."})
    old_text = o.text
    if "text" in payload:
        text = str(payload.get("text") or "").strip()
        if len(text) < 2:
            raise HTTPException(422, detail={"message": "متن گزینه باید حداقل ۲ نویسه باشد."})
        if text == "سایر":
            raise HTTPException(422, detail={"message": "متن گزینه نمی‌تواند «سایر» باشد."})
        dup = db.scalar(select(AcuteOption).where(AcuteOption.kind == o.kind, AcuteOption.text == text, AcuteOption.id != oid))
        if dup:
            raise HTTPException(422, detail={"message": "گزینهٔ دیگری با همین متن هست."})
        o.text = text
    if "is_active" in payload:
        o.is_active = bool(payload.get("is_active"))
    if o.text != old_text:
        tombstone_add(db, o.kind, old_text)
        tombstone_clear(db, o.kind, o.text)
    db.commit()
    log_activity(db, request, user, "template_acute_update", f"ویرایش گزینهٔ فرم حاد ({o.kind}) {oid}")
    return serialize_acute_option(o)


@router.delete("/acute-options/{oid}")
def delete_acute_option(oid: int, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    """حذف واقعی گزینهٔ فرم حاد — نسخهٔ 1.15.0.

    رکوردهای قبلی متن انتخابی خودشان را مستقل نگه می‌دارند؛ حذف گزینه فقط
    انتخاب‌های بعدی را محدود می‌کند.
    """
    o = db.get(AcuteOption, oid)
    if o is None:
        raise HTTPException(404, detail={"message": "گزینه یافت نشد."})
    text, kind = o.text, o.kind
    db.delete(o)
    # سنگ‌قبر — تا seed خودکار این گزینه را دوباره نسازد (1.15.1)
    tombstone_add(db, kind, text)
    db.commit()
    log_activity(db, request, user, "template_acute_delete", f"حذف گزینهٔ فرم حاد ({kind}): {text}")
    return {"message": "گزینه حذف شد."}


# ═══════════ متون و برچسب‌های فرم‌ها — نسخهٔ 1.15.0 ═══════════
# برچسب‌های قابل ویرایش هر فرم (نام/امضای مسئول اجرایی، عنوان بخش مشخصات،
# شماره تماس، تاریخ، بخش ۴، نقاط قوت، انتقادات و فیلدهای متنی فرم حاد)
# از همین صفحه ویرایش می‌شوند.


@router.get("/form-texts")
def list_form_texts(
    form: str | None = None,
    user: User = Depends(api_admin),
    db: Session = Depends(get_db),
):
    """فهرست برچسب‌های قابل ویرایش یک فرم + متن فعلی هر کدام."""
    from ..services.form_texts import TEXT_LABELS, get_form_texts

    key = _form_or_404(form)
    texts = get_form_texts(db, key)
    return [
        {"name": name, "label": TEXT_LABELS.get(name, name), "value": value}
        for name, value in texts.items()
    ]


@router.patch("/form-texts")
def update_form_texts(
    payload: dict,
    request: Request,
    user: User = Depends(api_admin),
    db: Session = Depends(get_db),
):
    """ذخیرهٔ متن جدید برچسب‌های یک فرم — کلید ناشناخته نادیده گرفته می‌شود."""
    from ..services.form_texts import save_form_texts

    key = _form_or_404(payload.get("form"))
    values = payload.get("values")
    if not isinstance(values, dict):
        raise HTTPException(422, detail={"message": "مقادیر برچسب‌ها ارسال نشده است."})
    saved = save_form_texts(db, key, values)
    log_activity(db, request, user, "template_texts_update", f"ویرایش متون فرم {key} ({saved} مورد)")
    return {"message": "متون فرم ذخیره شد.", "saved": saved}


@router.post("/acute-options/{oid}/move")
def move_acute_option(oid: int, payload: dict, request: Request, user: User = Depends(api_admin), db: Session = Depends(get_db)):
    o = db.get(AcuteOption, oid)
    if o is None:
        raise HTTPException(404, detail={"message": "گزینه یافت نشد."})
    direction = payload.get("direction")
    rows = list(
        db.scalars(
            select(AcuteOption).where(AcuteOption.kind == o.kind).order_by(AcuteOption.display_order, AcuteOption.id)
        ).all()
    )
    idx = next((i for i, r in enumerate(rows) if r.id == oid), None)
    if idx is None:
        raise HTTPException(404, detail={"message": "گزینه در این فهرست یافت نشد."})
    swap = idx - 1 if direction == "up" else idx + 1
    if 0 <= swap < len(rows):
        rows[idx], rows[swap] = rows[swap], rows[idx]
        for i, r in enumerate(rows):
            r.display_order = i + 1
        db.commit()
        log_activity(db, request, user, "template_acute_update", f"جابه‌جایی گزینهٔ فرم حاد ({o.kind}) {oid}")
    return {"message": "ترتیب به‌روزرسانی شد."}

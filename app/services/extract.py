# -*- coding: utf-8 -*-
"""استخراج آزاد داده از «تمام فرم‌ها» (نسخهٔ 1.7.0).

کاربر فرم(های) موردنظر را انتخاب می‌کند، بعد هر ستونی که می‌خواهد:
- ستون‌های پایهٔ رکورد (نام، کد ملی، استان، تاریخ، وضعیت تماس، مشاور، ...)
- و هر سؤال از هر فرم به انتخاب خودش

همهٔ قیدهای دسترسی مثل بقیهٔ گزارش‌ها اعمال می‌شود:
- «فقط داده‌های خودش» (دسترسی own_data)
- «فرم‌های مجاز» کاربر (users.allowed_forms)
پس هیچ رکورد یا سؤالی خارج از محدودهٔ دسترسی فاش نمی‌شود.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import ORG_NAME
from ..forms_registry import enabled_forms, form_short_title
from ..models import Question, Survey
from ..services.acute import acute_cell_value, acute_column_keys, acute_field_label, parse_acute_data
from ..services.workshop import parse_workshop_data, workshop_cell_value, workshop_column_keys, workshop_field_label
from ..utils.jalali import gdate_to_jalali_str, today_jalali_str

# ستون‌های پایهٔ هر رکورد — (کلید، برچسب)
BASE_FIELDS: list[tuple[str, str]] = [
    ("id", "شناسه"),
    ("form", "فرم"),
    ("first_name", "نام"),
    ("last_name", "نام خانوادگی"),
    ("national_code", "کد ملی"),
    ("phone", "شماره تماس"),
    ("province", "استان"),
    ("county", "شهرستان"),
    ("survey_date", "تاریخ نظرسنجی (شمسی)"),
    ("contact_option", "وضعیت تماس"),
    ("counselor", "مشاور"),
    ("service_type", "نوع خدمت"),
    ("service_date", "تاریخ دریافت خدمت"),
    ("criticism", "انتقادات و پیشنهادات"),
    ("created_at", "زمان ثبت"),
]

BASE_FIELD_KEYS = tuple(k for k, _ in BASE_FIELDS)
BASE_FIELD_LABELS = dict(BASE_FIELDS)

MAX_ROWS = 5000


def extract_schema(db: Session, user) -> dict:
    """ساختار انتخاب استخراج برای این کاربر: فرم‌های مجاز + ستون‌های هر فرم.

    فرم مورد حاد سؤال امتیازدهی ندارد؛ به‌جای آن فیلدهای اختصاصی‌اش
    (سن، نشانی، نوع خطر و…) با توکن «a:کلید» فهرست می‌شود (نسخهٔ 1.11.0).
    فرم کارگاه هم فیلدهای اختصاصی‌اش (عنوان، استاد، تاریخ و محل برگزاری +
    منابع اطلاع‌رسانی) با توکن «w:کلید» فهرست می‌شود (نسخهٔ 1.21.0 — نقص
    یافتهٔ بازبینی کامل: تا 1.20 فیلدهای کارگاه در استخراج داده نبودند).
    """
    from ..services.scope import visible_form_keys

    forms = enabled_forms()
    keys = visible_form_keys(user, db)
    if keys is not None:
        forms = [f for f in forms if f["key"] in keys]
    out_forms = []
    for f in forms:
        if f["key"] == "acute":
            items = [
                {"id": f"a:{k}", "token": f"a:{k}", "text": acute_field_label(k)}
                for k in acute_column_keys()
            ]
        elif f["key"] == "workshop":
            items = [
                {"id": f"w:{k}", "token": f"w:{k}", "text": workshop_field_label(k)}
                for k in workshop_column_keys()
            ]
        else:
            questions = db.scalars(
                select(Question)
                .where(Question.is_active.is_(True))
                .where(Question.form_keys.like(f"%{f['key']}%"))
                .order_by(Question.display_order, Question.id)
            ).all()
            items = [
                {"id": q.id, "token": f"q:{q.id}", "text": q.text} for q in questions
            ]
        out_forms.append(
            {
                "key": f["key"],
                "title": f["title"],
                "short_title": f["short_title"],
                "questions": items,
            }
        )
    return {
        "forms": out_forms,
        "base_fields": [{"key": k, "label": l} for k, l in BASE_FIELDS],
    }


def _resolve_columns(db: Session, field_tokens: list[str], selected_forms: list[str]) -> list[dict]:
    """تبدیل توکن‌های ستون («base:key»، «q:<id>» و «a:<کلید فیلد حاد>») به تعریف ستون‌ها.

    سؤال/فیلد نامعتبر نادیده گرفته می‌شود؛ هر ستون فقط اگر به یکی از فرم‌های
    انتخابی تعلق داشته باشد می‌آید.
    """
    columns: list[dict] = []
    seen_q: set[int] = set()
    seen_a: set[str] = set()
    for token in field_tokens:
        token = str(token).strip()
        if not token:
            continue
        if token.startswith("base:"):
            key = token[5:]
            if key in BASE_FIELD_KEYS and all(c["key"] != key for c in columns if c["kind"] == "base"):
                columns.append({"kind": "base", "key": key, "label": BASE_FIELD_LABELS[key]})
        elif token.startswith("a:"):
            key = token[2:]
            if key in seen_a or key not in acute_column_keys():
                continue
            # فیلد حاد فقط وقتی فرم حاد جزو فرم‌های انتخابی است
            if selected_forms and "acute" not in selected_forms:
                continue
            seen_a.add(key)
            columns.append(
                {
                    "kind": "acute_field",
                    "key": key,
                    "label": acute_field_label(key),
                    "form_key": "acute",
                }
            )
        elif token.startswith("w:"):
            key = token[2:]
            if key in seen_a or key not in workshop_column_keys():
                continue
            # فیلد کارگاه فقط وقتی فرم کارگاه جزو فرم‌های انتخابی است
            if selected_forms and "workshop" not in selected_forms:
                continue
            seen_a.add(key)
            columns.append(
                {
                    "kind": "workshop_field",
                    "key": key,
                    "label": workshop_field_label(key),
                    "form_key": "workshop",
                }
            )
        elif token.startswith("q:"):
            try:
                qid = int(token[2:])
            except ValueError:
                continue
            if qid in seen_q:
                continue
            q = db.get(Question, qid)
            if q is None or not q.is_active:
                continue
            # سؤال باید به یکی از فرم‌های انتخابی تعلق داشته باشد
            q_keys = [k.strip() for k in (q.form_keys or "").split(",") if k.strip()]
            common = sorted(set(q_keys) & set(selected_forms)) if q_keys else []
            if selected_forms and not common:
                continue
            seen_q.add(qid)
            columns.append(
                {
                    "kind": "question",
                    "id": q.id,
                    "label": q.text,
                    "form_key": common[0] if common else "tel",
                }
            )
    return columns


def _default_columns(db: Session, selected_forms: list[str]) -> list[dict]:
    """وقتی ستونی انتخاب نشده: همهٔ ستون‌های پایه + همهٔ ستون‌های فرم‌های انتخابی."""
    columns: list[dict] = [
        {"kind": "base", "key": k, "label": l} for k, l in BASE_FIELDS
    ]
    if selected_forms:
        if "acute" in selected_forms:
            for k in acute_column_keys():
                columns.append(
                    {
                        "kind": "acute_field",
                        "key": k,
                        "label": acute_field_label(k),
                        "form_key": "acute",
                    }
                )
        if "workshop" in selected_forms:
            # نسخهٔ 1.21.0 — فیلدهای اختصاصی کارگاه هم به‌صورت پیش‌فرض می‌آیند
            for k in workshop_column_keys():
                columns.append(
                    {
                        "kind": "workshop_field",
                        "key": k,
                        "label": workshop_field_label(k),
                        "form_key": "workshop",
                    }
                )
        q_rows = db.scalars(
            select(Question)
            .where(Question.is_active.is_(True))
            .order_by(Question.display_order, Question.id)
        ).all()
        for q in q_rows:
            q_keys = {k.strip() for k in (q.form_keys or "").split(",") if k.strip()}
            if q_keys & set(selected_forms):
                columns.append(
                    {
                        "kind": "question",
                        "id": q.id,
                        "label": q.text,
                        "form_key": sorted(q_keys & set(selected_forms))[0],
                    }
                )
    return columns


def _base_value(s: Survey, key: str) -> str:
    if key == "id":
        return str(s.id)
    if key == "form":
        return form_short_title(s.form_key)
    if key == "first_name":
        return s.first_name
    if key == "last_name":
        return s.last_name
    if key == "national_code":
        return s.national_code
    if key == "phone":
        return s.phone
    if key == "province":
        return s.province.name if s.province else ""
    if key == "county":
        return s.county.name if s.county else ""
    if key == "survey_date":
        return gdate_to_jalali_str(s.survey_date)
    if key == "contact_option":
        return s.contact_option.text if s.contact_option else ""
    if key == "counselor":
        return s.counselor or ""
    if key == "service_type":
        return s.service_type or ""
    if key == "service_date":
        return s.service_date or ""
    if key == "criticism":
        return getattr(s, "criticism", "") or ""
    if key == "created_at":
        import zoneinfo

        from ..config import TZ_NAME

        if not s.created_at:
            return ""
        local = s.created_at.astimezone(zoneinfo.ZoneInfo(TZ_NAME))
        return gdate_to_jalali_str(local.date()) + " — " + local.strftime("%H:%M")
    return ""


def build_extract(
    db: Session,
    user,
    *,
    forms: list[str] | None = None,
    fields: list[str] | None = None,
    q: str | None = None,
    province_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict:
    """خروجی استخراج: ستون‌ها + ردیف‌ها — همهٔ رکوردها در محدودهٔ دسترسی کاربر."""
    from ..services.scope import apply_record_scope, visible_form_keys

    enabled = {f["key"] for f in enabled_forms()}
    keys = visible_form_keys(user, db)
    allowed = set(enabled) if keys is None else (set(keys) & enabled)
    requested = {str(f).strip() for f in (forms or []) if str(f).strip()}
    selected = sorted(allowed & requested) if requested else sorted(allowed)

    if fields:
        columns = _resolve_columns(db, [str(f) for f in fields], selected)
    else:
        columns = _default_columns(db, selected)
    if not columns:
        columns = [{"kind": "base", "key": k, "label": l} for k, l in BASE_FIELDS]

    stmt = select(Survey).order_by(Survey.survey_date.desc(), Survey.id.desc())
    if user is not None:
        stmt = apply_record_scope(stmt, user, db)
    if selected:
        stmt = stmt.where(Survey.form_key.in_(selected))
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Survey.first_name.ilike(needle),
                Survey.last_name.ilike(needle),
                Survey.national_code.ilike(needle),
                Survey.phone.ilike(needle),
            )
        )
    if province_id:
        stmt = stmt.where(Survey.province_id == province_id)

    from ..utils.jalali import jalali_to_gregorian, parse_jalali_str

    pf = parse_jalali_str(date_from or "")
    if pf:
        gy, gm, gd = jalali_to_gregorian(*pf)
        stmt = stmt.where(Survey.survey_date >= dt.date(gy, gm, gd))
    pt = parse_jalali_str(date_to or "")
    if pt:
        gy, gm, gd = jalali_to_gregorian(*pt)
        stmt = stmt.where(Survey.survey_date <= dt.date(gy, gm, gd))

    rows_out: list[list[str]] = []
    for s in db.scalars(stmt).all()[:MAX_ROWS]:
        answers_by_id = {a.question_id: a.value_label for a in s.answers}
        answers_by_text = {a.question_text.strip(): a.value_label for a in s.answers if a.question_text}
        acute_data = (
            parse_acute_data(getattr(s, "acute_data", "") or "")
            if (s.form_key or "") == "acute"
            else {}
        )
        workshop_data = (
            parse_workshop_data(getattr(s, "extra_data", "") or "")
            if (s.form_key or "") == "workshop"
            else {}
        )
        row: list[str] = []
        for col in columns:
            if col["kind"] == "base":
                row.append(_base_value(s, col["key"]))
            elif col["kind"] == "acute_field":
                row.append(acute_cell_value(acute_data, col["key"]) if acute_data else "")
            elif col["kind"] == "workshop_field":
                # نسخهٔ 1.21.0 — مقدار فیلدهای اختصاصی کارگاه
                row.append(workshop_cell_value(workshop_data, col["key"]) if workshop_data else "")
            else:
                val = answers_by_id.get(col["id"])
                if val is None:
                    val = answers_by_text.get(col["label"].strip(), "")
                row.append(val or "")
        rows_out.append(row)

    return {
        "columns": columns,
        "rows": rows_out,
        "total": len(rows_out),
        "forms": selected,
        "truncated": len(rows_out) >= MAX_ROWS,
    }


def build_extract_excel(db: Session, user, **kwargs) -> tuple[bytes, str]:
    """همان استخراج، به‌صورت فایل اکسل — برگه راست‌به‌چپ با قالب رسمی سامانه."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    from ..services.excel_export import BODY_FONT, BORDER, CENTER, HEADER_FILL, HEADER_FONT

    result = build_extract(db, user, **kwargs)
    columns = result["columns"]

    wb = Workbook()
    ws = wb.active
    ws.title = "استخراج داده"
    ws.sheet_view.rightToLeft = True

    headers = []
    for col in columns:
        if col["kind"] == "question":
            headers.append(f"[{form_short_title(col.get('form_key'))}] {col['label']}")
        elif col["kind"] == "acute_field":
            headers.append(f"[{form_short_title('acute')}] {col['label']}")
        elif col["kind"] == "workshop_field":
            headers.append(f"[{form_short_title('workshop')}] {col['label']}")
        else:
            headers.append(col["label"])

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, len(headers)))
    title_cell = ws.cell(row=1, column=1, value=f"{ORG_NAME} — استخراج داده از فرم‌های نظرسنجی ({today_jalali_str()})")
    title_cell.font = Font(name="Vazirmatn", size=12, bold=True, color="BA376D")
    title_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 26

    for c_i, h in enumerate(headers, start=1):
        c = ws.cell(row=2, column=c_i, value=h)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[2].height = 40

    for r_i, row in enumerate(result["rows"], start=3):
        for c_i, val in enumerate(row, start=1):
            c = ws.cell(row=r_i, column=c_i, value=val)
            c.font = BODY_FONT
            c.alignment = Alignment(horizontal="right", vertical="center", wrap_text=False)
            c.border = BORDER

    # عرض ستون‌ها — سرستون‌های سؤال بلندند؛ عرض متعادل با wrap
    for c_i, h in enumerate(headers, start=1):
        width = min(46, max(10, (len(str(h)) * 1.1)))
        ws.column_dimensions[get_column_letter(c_i)].width = width
    ws.freeze_panes = "A3"

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue(), f"extract-{today_jalali_str().replace('/', '')}.xlsx"

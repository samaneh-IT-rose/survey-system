# -*- coding: utf-8 -*-
"""API استخراج آزاد داده از تمام فرم‌ها (نسخهٔ 1.7.0).

- GET /api/extract/schema        — فرم‌های مجاز کاربر + سؤال‌های هر فرم + ستون‌های پایه
- GET /api/extract               — ردیف‌ها با ستون‌های انتخابی (دسترسی «فقط خواندنی»)
- GET /api/extract/excel         — همان خروجی در قالب اکسل (دسترسی «خروجی اکسل»)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from ..auth import api_require_perm, api_require_section
from ..constants import PERM_EXPORT, PERM_VIEW
from ..database import get_db
from ..models import User
from ..services.extract import build_extract, build_extract_excel, extract_schema
from ..utils.activity import log_activity

router = APIRouter(
    prefix="/api/extract",
    tags=["extract"],
    # گروه‌های استانی (مسئول اجرایی/مدیر کلینیک) راه ندارند — نسخهٔ 1.14.0
    dependencies=[Depends(api_require_section("extract"))],
)


def _flatten(raw: list[str] | None) -> list[str]:
    """پارامترهای تکراری یا کاما-جدا را به فهرست یکنواخت تبدیل می‌کند.

    صفحهٔ استخراج داده فیلدها را به‌صورت پارامتر تکراری («fields=a&fields=b»)
    می‌فرستد؛ فراخوانی مستقیم API هم می‌تواند کاما-جدا باشد. هر دو سبک
    پذیرفته می‌شود (رفع اشکال پیشین: فقط آخرین مقدار دیده می‌شد).
    """
    out: list[str] = []
    for chunk in raw or []:
        out.extend([f for f in str(chunk).split(",") if f.strip()])
    return out


def _params(
    forms: list[str] | None = Query(None),
    fields: list[str] | None = Query(None),
    q: str | None = None,
    province_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict:
    """پارس پارامترهای مشترک کوئری — فهرست‌ها با کاما یا پارامتر تکراری."""
    return {
        "forms": _flatten(forms),
        "fields": _flatten(fields),
        "q": q,
        "province_id": province_id,
        "date_from": date_from,
        "date_to": date_to,
    }


@router.get("/schema")
def get_schema(user: User = Depends(api_require_perm(PERM_VIEW)), db: Session = Depends(get_db)):
    return extract_schema(db, user)


@router.get("")
def extract_data(
    forms: list[str] | None = Query(None),
    fields: list[str] | None = Query(None),
    q: str | None = None,
    province_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    user: User = Depends(api_require_perm(PERM_VIEW)),
    db: Session = Depends(get_db),
):
    return build_extract(db, user, **_params(forms, fields, q, province_id, date_from, date_to))


@router.get("/excel")
def extract_excel(
    request: Request,
    forms: list[str] | None = Query(None),
    fields: list[str] | None = Query(None),
    q: str | None = None,
    province_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    user: User = Depends(api_require_perm(PERM_EXPORT)),
    db: Session = Depends(get_db),
):
    content, filename = build_extract_excel(db, user, **_params(forms, fields, q, province_id, date_from, date_to))
    log_activity(db, request, user, "extract_excel", f"استخراج داده — {filename}")
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

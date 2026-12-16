# -*- coding: utf-8 -*-
"""کد پیگیری یکتا و ثابت برای هر پاسخ ثبت‌شده — نسخهٔ 1.20.0 (سفارش کارفرما).

تفاوت با «کد فرم»: کد فرم (مثل RS-PS-09-01) شناسهٔ «نوع فرم» است؛ کد پیگیری
شناسهٔ «خودِ پاسخ» است — در پیام ثبت موفق، جزئیات پاسخ و PDF درج می‌شود،
برای پاسخ‌های قبلی هم بدون تغییر محتوایشان صادر می‌شود (backfill در استارت)
و مشاهده/چاپ مجدد هرگز آن را عوض نمی‌کند.

طراحی امنیتی: دانستن کد پیگیری به‌تنهایی هیچ مجوز مشاهده‌ای نمی‌دهد — هیچ
مسیر عمومی «جست‌وجو با کد» وجود ندارد؛ کد فقط داخل سامانه با کنترل دسترسی
نمایش داده می‌شود. برای همین کد تصادفیِ بدون معنا تولید می‌شود (نه ترتیبی
قابل حدس).
"""
from __future__ import annotations

import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Survey

# الفبای بدون نویسهٔ گیج‌کننده (بدون 0/O و 1/I) — ۳۲ نویسه
_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_CODE_LEN = 8
PREFIX = "TR-"


def _new_random_code() -> str:
    body = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LEN))
    return PREFIX + body


def generate_tracking_code(db: Session) -> str:
    """کد پیگیری یکتا — با کنترل یکتایی در دیتابیس (هیچ دو پاسخی کد یکسان ندارند)."""
    for _ in range(50):
        code = _new_random_code()
        exists = db.scalar(select(func.count()).select_from(Survey).where(Survey.tracking_code == code))
        if not exists:
            return code
    # عملاً هرگز رخ نمی‌دهد؛ برای اطمینان خطای روشن به‌جای کد تکراری
    raise RuntimeError("could not generate a unique tracking code")


def backfill_tracking_codes(db: Session) -> int:
    """صدور کد پیگیری برای پاسخ‌های قدیمی — بدون تغییر هیچ محتوای دیگری.

    idempotent: فقط رکوردهای بدون کد پردازش می‌شوند؛ کد موجود هرگز عوض نمی‌شود
    (مشاهده یا چاپ مجدد کد را تغییر نمی‌دهد).
    """
    rows = db.scalars(select(Survey).where(Survey.tracking_code == "")).all()
    if not rows:
        return 0
    for s in rows:
        s.tracking_code = generate_tracking_code(db)
    db.commit()
    return len(rows)

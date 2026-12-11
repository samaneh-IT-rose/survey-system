# -*- coding: utf-8 -*-
"""بازیابی رمز کاربران برای مدیر سامانه — نسخهٔ 1.17.0.

درخواست مستقیم کارفرما: «مدیر سامانه بتواند رمز عبور کاربران دیگر را ببیند
و اگر نیاز بود آن را عوض کند». امکان تغییر رمز از قبل وجود دارد و حفظ
می‌شود؛ این ماژول بخش «دیدن رمز» را برآورده می‌کند:

- هرجا رمزی در سامانه تنظیم می‌شود (seed، ثبت‌نام، تغییر رمز، بازنشانی مدیر،
  bootstrap) نسخهٔ رمزشدهٔ بازیابی‌شدنی آن در ستون users.password_enc
  ذخیره می‌شود (store_user_password در utils/security.py).
- کاربرانی که پیش از این نسخه ساخته شده‌اند و هنوز رمز اولیهٔ شناخته‌شده
  (رمز یکسان seed مثل rose1234، کد ملی یا شماره همراه) دارند، در استارت
  برنامه به‌صورت امن شناسایی و پر می‌شوند — رمز تغییرکرده هرگز حدس زده
  نمی‌شود و ستون خالی می‌ماند («نامشخص — پس از بازنشانی نمایش داده می‌شود»).
- کلید رمزنگاری از data/secret.key مشتق می‌شود؛ پس بدون دسترسی به سرور،
  این ستون بی‌معناست.

نکتهٔ امنیتی: دیدن رمز فقط برای «مدیر سامانه» است و هر بار در لاگ فعالیت
ثبت می‌شود (action = password_viewed) — بدون ذخیرهٔ خود رمز در لاگ.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import User
from ..utils.security import encrypt_secret, verify_password

# رمزهای اولیه‌ای که سامانه در گذشته به‌صورت خودکار برای کاربران گذاشته است.
# فقط اگر هشِ کاربر با یکی از این‌ها «مطابقت» کرد، نسخهٔ رمزشده ذخیره می‌شود؛
# پس هیچ رمز تغییرکرده‌ای اشتباه ثبت نمی‌شود.
KNOWN_DEFAULTS = ("rose1234",)


def _candidates_for(user: User) -> list[str]:
    """رمزهای محتمل اولیه برای این کاربر — فقط مقادیر مشخص خودش + رمزهای سراسری."""
    out: list[str] = []
    for value in (user.national_id or "", user.phone or ""):
        value = str(value).strip()
        if value and value not in out:
            out.append(value)
    for value in KNOWN_DEFAULTS:
        if value not in out:
            out.append(value)
    return out


def backfill_recoverable_passwords(db: Session, limit: int | None = None) -> int:
    """پرکردن password_enc برای کاربرانی که رمزشان هنوز یکی از رمزهای اولیه است.

    idempotent — در هر استارت فقط کاربرانِ دارای password_enc خالی بررسی
    می‌شوند و فقط در صورت تطبیق واقعی با رمز اولیه ذخیره می‌شود.
    پارامتر limit برای آزمون (تعداد محدود کاربر).
    """
    filled = 0
    users = db.scalars(select(User)).all()
    for u in users:
        if limit is not None and filled >= limit:
            break
        if (getattr(u, "password_enc", "") or ""):
            continue
        if not u.password_hash:
            continue
        for candidate in _candidates_for(u):
            if verify_password(candidate, u.password_hash):
                u.password_enc = encrypt_secret(candidate)
                filled += 1
                break
    if filled:
        db.commit()
    return filled

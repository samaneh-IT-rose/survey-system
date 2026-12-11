# -*- coding: utf-8 -*-
"""سنگ‌قبرهای الگو — نسخهٔ 1.15.1.

وقتی مدیر سامانه از «مدیریت الگو» سؤالی را حذف می‌کند یا متنش را ویرایش
می‌کند، متن قبلی به‌عنوان «سنگ‌قبر» ثبت می‌شود تا همگام‌سازی خودکار
(ensure_form_templates در استارت برنامه و scripts/update_template.py در
زمان آپدیت) دیگر همان متن رسمی را بازسازی نکند.

بدون این مکانیزم، هر ری‌استارت سرویس، حذف/ویرایش/غیرفعال‌سازی مدیر را
بی‌اثر می‌کرد — مشکل واقعی گزارش‌شدهٔ سفارش‌دهنده در 1.15.0.

قواعد:
  - حذف موفق → سنگ‌قبر متن (تا دیگر ساخته نشود).
  - ویرایش متن → سنگ‌قبر متن قدیمی + پاک‌کردن سنگ‌قبر متن جدید
    (اگر مدیر متن رسمی قبلی را عمداً برگردانده باشد، همگام‌سازی دوباره
    مسئولش می‌شود).
  - افزودن متن → پاک‌کردن سنگ‌قبر همان متن (مدیر عمداً برگردانده).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import TemplateTombstone


def tombstone_add(db: Session, kind: str, text: str) -> None:
    """ثبت سنگ‌قبر برای یک متن الگو — idempotent."""
    t = (text or "").strip()
    if not t:
        return
    dup = db.scalar(
        select(TemplateTombstone).where(TemplateTombstone.kind == kind, TemplateTombstone.text == t)
    )
    if dup is None:
        db.add(TemplateTombstone(kind=kind, text=t))
        db.flush()


def tombstone_clear(db: Session, kind: str, text: str) -> None:
    """پاک‌کردن سنگ‌قبر — وقتی مدیر همان متن را عمداً برمی‌گرداند."""
    t = (text or "").strip()
    if not t:
        return
    for row in db.scalars(
        select(TemplateTombstone).where(TemplateTombstone.kind == kind, TemplateTombstone.text == t)
    ).all():
        db.delete(row)
    db.flush()


def tombstone_keys(db: Session) -> set[tuple[str, str]]:
    """همهٔ سنگ‌قبرها به‌صورت مجموعهٔ (kind, text) — برای همگام‌سازی."""
    return {
        (r.kind, r.text.strip())
        for r in db.scalars(select(TemplateTombstone)).all()
    }

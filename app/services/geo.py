# -*- coding: utf-8 -*-
"""مهره‌سازی ادغامی استان‌ها و شهرستان‌های رسمی در استارت برنامه (نسخهٔ 1.9.0).

دادهٔ فایل اکسل رسمی سفارش‌دهنده (app/seed_data/locations.py) با دیتابیس
موجود «ادغام» می‌شود، نه جایگزینی:
- استان یا شهرستانی که در دیتابیس هست (حتی اگر در فهرست رسمی نباشد، مثل
  شهرستان‌های دستیِ قبلی) دست‌نخورده می‌ماند و هیچ رکوردی قطع ارتباط نمی‌شود؛
- استان/شهرستان رسمیِ غایب اضافه می‌شود؛
- تطبیق نام با کلید نرمال‌شده (بدون فاصله/نیم‌فاصله، نویسه‌های عربی→فارسی)
  انجام می‌شود تا املاهای نزدیک («بیله‌سوار» / «بيله سوار») ردیف تکراری نسازند.
عملیات idempotent است — در هر استارت فقط موارد واقعاً غایب ساخته می‌شوند.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import County, Province

_CHAR_MAP = str.maketrans({
    "ي": "ی", "ك": "ک", "ى": "ی", "ۀ": "ه", "ة": "ه",
    "أ": "ا", "إ": "ا", "ٱ": "ا",
})


def match_key(s: str) -> str:
    """کلید مقایسهٔ نام استان/شهرستان — مستقل از نویسه‌عربی، فاصله و نیم‌فاصله."""
    s = (s or "").translate(_CHAR_MAP)
    return re.sub(r"[\s\u200c\u200f\u200e\u200b]+", "", s)


def find_province_by_name(db: Session, name: str) -> Province | None:
    """یافتن استان با تطبیق نرم نام (نسخهٔ 1.17.0 — ریشهٔ باگ کهگیلویه).

    نام استان در اکسل رسمی «کهگیلویه و بویر احمد» است و در فهرست رسمی
    «کهگیلویه و بویراحمد» — تطبیق دقیق رشته پیدا نمی‌کرد و کاربر آن استان
    هیچ شهرستانی نمی‌دید و نمی‌توانست فرم ثبت کند. اکنون با کلید
    نرمال‌شده (بدون فاصله/نیم‌فاصله، عربی→فارسی) تطبیق داده می‌شود.
    """
    key = match_key(name)
    if not key:
        return None
    for p in db.scalars(select(Province)).all():
        if match_key(p.name) == key:
            return p
    return None


def normalize_province_name(name: str, db: Session | None = None) -> str:
    """نام استان ورودی را برای ذخیره یکدست می‌کند.

    اگر در دیتابیس (یا فهرست رسمی) هم‌کلیدِ آن باشیم، نام رسمی همان ردیف
    برگردانده می‌شود تا کاربرانِ ساخته‌شده از اکسل دقیقاً هم‌نام جدول باشند.
    """
    s = (name or "").translate(_CHAR_MAP)
    s = re.sub(r"[\u200c\u200f\u200e\u200b]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if db is not None:
        prov = find_province_by_name(db, s)
        if prov is not None:
            return prov.name
    return s


def heal_user_province_names(db: Session) -> dict:
    """اصلاح نام استان کاربران موجود بر اساس فهرست رسمی — نسخهٔ 1.17.0.

    کاربرانی که نام استانشان با املای فایل اکسل ثبت شده (مثل «کهگیلویه و
    بویر احمد» با فاصلهٔ اضافه یا «سيستان» با «ي» عربی) به نام رسمی جدول
    استان‌ها نزدیک می‌شوند تا محدودیت استانی و لیست شهرستان‌ها برایشان کار کند.
    idempotent — فقط نام‌هایی که واقعاً متفاوت‌اند تغییر می‌کنند.
    """
    from ..models import User

    provinces = {match_key(p.name): p.name for p in db.scalars(select(Province)).all()}
    fixed = 0
    for u in db.scalars(select(User)).all():
        raw = (u.province_name or "").strip()
        if not raw:
            continue
        official = provinces.get(match_key(raw))
        if official and official != raw:
            u.province_name = official
            fixed += 1
    if fixed:
        db.commit()
    return {"users_fixed": fixed}


def ensure_official_locations(db: Session) -> dict:
    """ادغام فهرست رسمی استان/شهرستان با دیتابیس — idempotent و بدون حذف."""
    from ..seed_data.locations import LOCATIONS

    provinces = {match_key(p.name): p for p in db.scalars(select(Province)).all()}
    new_provinces = 0
    new_counties = 0

    for prov_name, county_names in LOCATIONS.items():
        prov = provinces.get(match_key(prov_name))
        if prov is None:
            prov = Province(name=prov_name)
            db.add(prov)
            db.flush()
            provinces[match_key(prov_name)] = prov
            new_provinces += 1
        existing = {match_key(c.name) for c in db.scalars(
            select(County).where(County.province_id == prov.id)
        ).all()}
        for town in county_names:
            if match_key(town) in existing:
                continue
            db.add(County(province_id=prov.id, name=town))
            existing.add(match_key(town))
            new_counties += 1

    if new_provinces or new_counties:
        db.commit()
    return {"provinces_added": new_provinces, "counties_added": new_counties}

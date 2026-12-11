# -*- coding: utf-8 -*-
"""مدیریت کلیدهای وب‌سرویس — فقط مدیر.

کلید کامل فقط هنگام ساخت یک‌بار نمایش داده می‌شود؛ در دیتابیس فقط هش آن
ذخیره می‌شود (مثل رمز عبور).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import api_admin
from ..database import get_db
from ..models import ApiKey, User
from ..utils.activity import log_activity
from ..utils.security import generate_api_key

router = APIRouter(prefix="/api/keys", tags=["api-keys"])

VALID_SCOPES = tuple(ApiKey.SCOPE_LABELS.keys())


def _clean_scopes(payload_scopes) -> list[str] | None:
    """محدوده‌های ارسالی — None یعنی در درخواست نیامده؛ خالی یعنی همهٔ مجوزها."""
    if payload_scopes is None:
        return None
    if not isinstance(payload_scopes, (list, tuple)):
        raise HTTPException(422, detail={"message": "محدوده‌ها باید فهرست باشند."})
    out: list[str] = []
    for s in payload_scopes:
        scope = str(s).strip()
        if scope not in VALID_SCOPES:
            raise HTTPException(422, detail={"message": f"محدودهٔ «{scope}» معتبر نیست."})
        if scope not in out:
            out.append(scope)
    return out


def serialize_key(k: ApiKey) -> dict:
    return {
        "id": k.id,
        "name": k.name,
        "key_prefix": k.key_prefix,
        "is_active": k.is_active,
        # نسخهٔ 1.17.0 — محدودهٔ مجاز؛ خالی یعنی همهٔ مجوزها (کلید قدیمی)
        "scopes": k.scope_keys,
        "created_at": k.created_at.isoformat() if k.created_at else None,
        "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
    }


@router.get("")
def list_keys(admin: User = Depends(api_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApiKey).order_by(ApiKey.id)).all()
    return [serialize_key(k) for k in rows]


@router.post("")
def create_key(payload: dict, admin: User = Depends(api_admin), db: Session = Depends(get_db)):
    name = str(payload.get("name") or "").strip()
    if not (2 <= len(name) <= 120):
        raise HTTPException(422, detail={"message": "نام سیستم متصل باید بین ۲ تا ۱۲۰ نویسه باشد."})

    key, key_hash, key_prefix = generate_api_key()
    scopes = _clean_scopes(payload.get("scopes"))
    item = ApiKey(name=name, key_hash=key_hash, key_prefix=key_prefix)
    if scopes is not None:
        item.scopes = ",".join(scopes)
    db.add(item)
    db.commit()
    scope_txt = "محدوده: " + ("، ".join(item.scope_keys) if item.scope_keys else "همهٔ مجوزها")
    log_activity(db, None, admin, "apikey_create", f"کلید جدید برای «{name}» — {scope_txt}")
    db.refresh(item)
    return {
        "message": "کلید ساخته شد. این کلید فقط همین یک‌بار نمایش داده می‌شود — همین حالا کپی کن!",
        "key": key,
        "record": serialize_key(item),
    }


@router.patch("/{key_id}")
def update_key(key_id: int, payload: dict, admin: User = Depends(api_admin), db: Session = Depends(get_db)):
    item = db.get(ApiKey, key_id)
    if item is None:
        raise HTTPException(404, detail={"message": "کلید یافت نشد."})
    changes: list[str] = []
    if "is_active" in payload:
        active = bool(payload["is_active"])
        if active != item.is_active:
            item.is_active = active
            changes.append("فعال" if active else "غیرفعال")
    if "scopes" in payload:
        scopes = _clean_scopes(payload.get("scopes"))
        new_raw = ",".join(scopes or [])
        if new_raw != (item.scopes or ""):
            item.scopes = new_raw
            changes.append("محدوده → " + ("، ".join(item.scope_keys) if item.scope_keys else "همهٔ مجوزها"))
    if not changes:
        raise HTTPException(422, detail={"message": "پارامتری برای تغییر ارسال نشده است."})
    db.commit()
    action = "apikey_revoke" if "غیرفعال" in changes else "apikey_update"
    log_activity(
        db,
        None,
        admin,
        action,
        f"کلید «{item.name}»: {'، '.join(changes)}",
    )
    db.refresh(item)
    return {"message": "وضعیت کلید به‌روزرسانی شد.", "record": serialize_key(item)}

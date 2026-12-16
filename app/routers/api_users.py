# -*- coding: utf-8 -*-
"""مدیریت کاربران — فقط مدیر سامانه: ایجاد، ویرایش، فعال/غیرفعال، بازنشانی رمز،
تعیین سطح کاربری، نقش و سطوح دسترسی + ورود گروهی کاربران از فایل اکسل (نسخهٔ 1.7.0).

منطق ورود اکسل در app/services/users_import.py است — همان منطق را دستور
seed سرور (python -m app.seed_users) هم استفاده می‌کند تا رفتار یکسان باشد.
"""
from __future__ import annotations

import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import api_admin
from ..constants import (
    LAYER_LABELS,
    LAYER_PROVINCE,
    LEVEL_ADMIN,
    LEVEL_LABELS,
    PERMISSIONS,
    VALID_LAYERS,
    VALID_LEVELS,
    VALID_PERMISSIONS,
)
from ..database import get_db
from ..forms_registry import form_by_key
from ..models import User
from ..services.roles import role_default_perms, role_row, valid_role_keys
from ..services.users_import import (
    ROLE_AUTO,
    VALID_USERNAME_RE as _VALID_USERNAME,
    import_users_from_bytes,
    norm_digits as _norm_digits,
    norm_text as _norm_text,
    validate_forms_csv as _validate_forms_csv,
)
from ..utils.activity import log_activity
from ..utils.security import decrypt_secret, store_user_password

router = APIRouter(prefix="/api/users", tags=["users"])


def _profile_from_payload(payload: dict, target: User | None = None, db: Session | None = None) -> tuple[dict, list[str]]:
    """استخراج فیلدهای مشخصات سازمانی از payload — فقط کلیدهای ارسال‌شده.

    خروجی: (values، نام فیلدهای تغییرکرده) — برای ثبت در لاگ تغییرات.
    """
    values: dict[str, str] = {}
    labels: dict[str, str] = {
        "national_id": "کد ملی",
        "province_name": "استان",
        "phone": "شماره همراه",
        "position": "سمت",
        "department": "ادارهٔ استان",
        "notes": "توضیحات",
    }
    changed: list[str] = []
    for key, label in labels.items():
        if key not in payload:
            continue
        if key == "national_id":
            v = _norm_digits(payload.get(key), zfill=10)[:10]
        elif key == "phone":
            v = _norm_digits(payload.get(key), zfill=11)[:15]
        elif key == "notes":
            v = _norm_text(payload.get(key), 1000)
        else:
            v = _norm_text(payload.get(key), 80)
        values[key] = v
        if target is None or getattr(target, key) != v:
            changed.append(label)
    # شناسهٔ ثابت استان — نسخهٔ 1.20.0: با تغییر استان کاربر، شناسهٔ ثابت هم
    # از فهرست رسمی پر می‌شود (تخصیص/فیلتر با شناسه، نه متن نام)
    if "province_name" in values and db is not None:
        from ..services.geo import find_province_by_name, normalize_province_name

        # نام استان به نام رسمی جدول استان‌ها یکدست می‌شود (مثل ورود اکسل) +
        # شناسهٔ ثابت استان برای تخصیص/فیلتر (نسخهٔ 1.20.0)
        values["province_name"] = normalize_province_name(values["province_name"], db)
        prov = find_province_by_name(db, values["province_name"]) if values["province_name"] else None
        values["province_id"] = prov.id if prov is not None else None
        if target is None or getattr(target, "province_id", None) != values["province_id"]:
            changed.append("شناسهٔ استان")
    # لایهٔ دسترسی سازمانی (نسخهٔ 1.9.0) — فقط مقادیر معتبر پذیرفته می‌شود
    if "access_layer" in payload:
        layer = str(payload.get("access_layer") or "").strip()
        if layer not in VALID_LAYERS:
            raise HTTPException(422, detail={"message": "لایهٔ دسترسی معتبر نیست — «سطح استان» یا «ادارهٔ استان»."})
        values["access_layer"] = layer
        if target is None or getattr(target, "access_layer", "") != layer:
            changed.append("لایهٔ دسترسی → " + LAYER_LABELS.get(layer, layer))
    return values, changed


def serialize_user(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "full_name": u.full_name,
        "role": u.role,
        "role_label": u.role_label,
        "level": u.level,
        "level_label": LEVEL_LABELS.get(u.level, u.level),
        "is_admin_level": u.is_admin_level,
        "permissions": u.permission_keys,
        "effective_permissions": u.effective_permissions,
        "allowed_forms": u.allowed_form_keys,
        "national_id": u.national_id,
        "province_name": u.province_name,
        "phone": u.phone,
        "position": u.position,
        "access_layer": u.access_layer,
        "access_layer_label": u.access_layer_label,
        "department": u.department,
        "notes": u.notes,
        "is_active": u.is_active,
        "must_change_password": u.must_change_password,
        # نسخهٔ 1.17.0 — آیا رمزِ بازیابی‌شدنی (قابل نمایش به مدیر) ذخیره شده؟
        "has_password_enc": u.has_recoverable_password,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
    }


@router.get("/meta")
def users_meta(admin: User = Depends(api_admin), db: Session = Depends(get_db)):
    """گزینه‌های مجاز برای فرم مدیریت کاربران: سطوح، نقش‌ها، دسترسی‌ها و فرم‌ها.

    نقش‌ها از جدول roles می‌آیند (سیستمی + سفارشی)؛ default_permissions هر نقش
    همان دسترسی‌هایی است که هنگام انتخاب نقش در فرم کاربر تیک می‌خورد.
    """
    from ..forms_registry import enabled_forms
    from ..services.roles import list_roles

    return {
        "levels": [{"value": lv, "label": LEVEL_LABELS[lv]} for lv in VALID_LEVELS],
        "roles": [
            {
                "value": r.key,
                "label": r.name,
                "description": r.description or "",
                "default_permissions": role_default_perms(db, r.key) or ["view"],
                "is_system": bool(r.is_system),
            }
            for r in list_roles(db)
        ],
        "permissions": [{"value": key, "label": label} for key, label in PERMISSIONS],
        "forms": enabled_forms(),
        # لایه‌های دسترسی سازمانی (نسخهٔ 1.9.0): سطح استان / ادارهٔ استان
        "access_layers": [{"value": key, "label": label} for key, label in LAYER_LABELS.items()],
    }


def _count_active_admins(db: Session, exclude_id: int | None = None) -> int:
    """تعداد کاربران فعال با سطح «مدیر سامانه» — برای حفاظت از آخرین مدیر."""
    stmt = select(User).where(User.is_active.is_(True))
    rows = db.scalars(stmt).all()
    return sum(1 for u in rows if u.is_admin_level and u.id != exclude_id)


def _clean_permissions(payload_permissions) -> list[str] | None:
    """اعتبارسنجی فهرست دسترسی‌های ارسالی — None یعنی در درخواست نیامده."""
    if payload_permissions is None:
        return None
    if not isinstance(payload_permissions, (list, tuple)):
        raise HTTPException(422, detail={"message": "سطوح دسترسی باید فهرست باشد."})
    keys: list[str] = []
    for p in payload_permissions:
        key = str(p).strip()
        if key not in VALID_PERMISSIONS:
            raise HTTPException(422, detail={"message": f"سطح دسترسی «{key}» معتبر نیست."})
        if key not in keys:
            keys.append(key)
    return keys


def _clean_allowed_forms(payload_forms) -> list[str] | None:
    """اعتبارسنجی «فرم‌های مجاز» ارسالی — None یعنی در درخواست نیامده."""
    if payload_forms is None:
        return None
    if not isinstance(payload_forms, (list, tuple)):
        raise HTTPException(422, detail={"message": "فرم‌های مجاز باید فهرست باشد."})
    keys: list[str] = []
    for f in payload_forms:
        key = str(f).strip()
        if form_by_key(key) is None:
            raise HTTPException(422, detail={"message": f"فرم «{key}» معتبر نیست."})
        if key not in keys:
            keys.append(key)
    return keys


@router.get("")
def list_users(admin: User = Depends(api_admin), db: Session = Depends(get_db)):
    from ..services.roles import attach_role

    rows = db.scalars(select(User).order_by(User.id)).all()
    return [serialize_user(attach_role(u, db)) for u in rows]


@router.post("")
def create_user(payload: dict, admin: User = Depends(api_admin), db: Session = Depends(get_db)):
    username = str(payload.get("username") or "").strip().lower()
    full_name = str(payload.get("full_name") or "").strip()
    role = str(payload.get("role") or "").strip()
    level = str(payload.get("level") or "user").strip()
    password = str(payload.get("password") or "")
    perms = _clean_permissions(payload.get("permissions"))

    if not _VALID_USERNAME.match(username):
        raise HTTPException(
            422,
            detail={"message": "نام کاربری باید ۳ تا ۶۰ نویسه و فقط حروف/رقم/نقطه/زیرخط لاتین باشد."},
        )
    if db.scalars(select(User).where(User.username == username)).first():
        raise HTTPException(422, detail={"message": "این نام کاربری قبلاً ثبت شده است."})
    if role not in valid_role_keys(db):
        raise HTTPException(422, detail={"message": "نقش معتبر نیست."})
    if level not in VALID_LEVELS:
        raise HTTPException(422, detail={"message": "سطح کاربری معتبر نیست."})
    if len(password) < 6:
        raise HTTPException(422, detail={"message": "رمز عبور باید حداقل ۶ نویسه باشد."})
    allowed_forms = _clean_allowed_forms(payload.get("allowed_forms"))
    profile, _ = _profile_from_payload(payload, db=db)

    user = User(
        username=username,
        full_name=full_name or username,
        role=role,
        level=level,
        permissions=",".join(perms) if perms is not None else "",
        allowed_forms=",".join(allowed_forms) if allowed_forms is not None else "",
        must_change_password=bool(payload.get("must_change_password", True)),
        national_id=profile.get("national_id", ""),
        province_name=profile.get("province_name", ""),
        phone=profile.get("phone", ""),
        position=profile.get("position", ""),
        access_layer=profile.get("access_layer", LAYER_PROVINCE),
        department=profile.get("department", ""),
        notes=profile.get("notes", ""),
    )
    store_user_password(user, password)
    db.add(user)
    db.commit()
    role_label = role_row(db, role).name if role_row(db, role) else role
    log_activity(
        db,
        None,
        admin,
        "user_create",
        f"ایجاد کاربر {username} — سطح {LEVEL_LABELS[level]}، نقش {role_label}",
    )
    db.refresh(user)
    from ..services.roles import attach_role

    attach_role(user, db)
    return {"message": f"کاربر «{user.username}» ساخته شد.", "record": serialize_user(user)}


@router.patch("/{user_id}")
def update_user(user_id: int, payload: dict, admin: User = Depends(api_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, detail={"message": "کاربر یافت نشد."})

    changes: list[str] = []

    if "full_name" in payload:
        user.full_name = str(payload["full_name"]).strip() or user.username
        changes.append("نام")

    profile, profile_changed = _profile_from_payload(payload, target=user, db=db)
    for key, val in profile.items():
        setattr(user, key, val)
    if profile_changed:
        changes.append("مشخصات (" + "، ".join(profile_changed) + ")")

    if "level" in payload:
        level = str(payload["level"]).strip()
        if level not in VALID_LEVELS:
            raise HTTPException(422, detail={"message": "سطح کاربری معتبر نیست."})
        if level != user.level:
            if user.id == admin.id:
                raise HTTPException(422, detail={"message": "نمی‌توانید سطح دسترسی خودتان را تغییر دهید."})
            if user.is_admin_level and level != LEVEL_ADMIN and _count_active_admins(db, exclude_id=user.id) == 0:
                raise HTTPException(422, detail={"message": "حداقل یک مدیر سامانهٔ فعال باید باقی بماند."})
            user.level = level
            changes.append(f"سطح → {LEVEL_LABELS[level]}")

    if "role" in payload:
        role = str(payload["role"]).strip()
        if role not in valid_role_keys(db):
            raise HTTPException(422, detail={"message": "نقش معتبر نیست."})
        if role != user.role:
            if user.id == admin.id:
                raise HTTPException(422, detail={"message": "نمی‌توانید نقش خودتان را تغییر دهید."})
            if user.is_admin_level and role != "admin" and _count_active_admins(db, exclude_id=user.id) == 0:
                raise HTTPException(422, detail={"message": "حداقل یک مدیر سامانهٔ فعال باید باقی بماند."})
            user.role = role
            _rr = role_row(db, role)
            changes.append(f"نقش → {_rr.name if _rr else role}")

    if "permissions" in payload:
        perms = _clean_permissions(payload.get("permissions")) or []
        new_raw = ",".join(perms)
        if new_raw != (user.permissions or ""):
            user.permissions = new_raw
            names = "، ".join(
                label for key, label in PERMISSIONS if key in perms
            ) or "پیش‌فرض نقش"
            changes.append(f"سطوح دسترسی → {names}")

    if "is_active" in payload:
        active = bool(payload["is_active"])
        if active != user.is_active:
            if user.id == admin.id:
                raise HTTPException(422, detail={"message": "نمی‌توانید حساب خودتان را غیرفعال کنید."})
            if not active and user.is_admin_level and _count_active_admins(db, exclude_id=user.id) == 0:
                raise HTTPException(422, detail={"message": "حداقل یک مدیر سامانهٔ فعال باید باقی بماند."})
            user.is_active = active
            changes.append("فعال" if active else "غیرفعال")

    if "password" in payload:
        password = str(payload["password"] or "")
        if len(password) < 6:
            raise HTTPException(422, detail={"message": "رمز عبور باید حداقل ۶ نویسه باشد."})
        store_user_password(user, password)
        user.must_change_password = True
        changes.append("بازنشانی رمز")

    if "allowed_forms" in payload:
        forms = _clean_allowed_forms(payload.get("allowed_forms")) or []
        new_raw = ",".join(forms)
        if new_raw != (user.allowed_forms or ""):
            user.allowed_forms = new_raw
            if forms:
                titles = "، ".join(form_by_key(k)["short_title"] for k in forms if form_by_key(k))
                changes.append(f"فرم‌های مجاز → {titles}")
            else:
                changes.append("فرم‌های مجاز → همه")

    if not changes:
        raise HTTPException(422, detail={"message": "تغییری برای ذخیره ارسال نشده است."})

    db.commit()
    log_activity(db, None, admin, "user_update", f"کاربر {user.username}: {'، '.join(changes)}")
    db.refresh(user)
    from ..services.roles import attach_role

    attach_role(user, db)
    return {"message": "تغییرات کاربر ذخیره شد.", "record": serialize_user(user)}


@router.delete("/{user_id}")
def delete_user(user_id: int, admin: User = Depends(api_admin), db: Session = Depends(get_db)):
    """حذف کامل کاربر — نسخهٔ 1.15.0 (به‌علاوهٔ فعال/غیرفعال قبلی).

    محافظت‌ها:
    - مدیر نمی‌تواند خودش را حذف کند؛
    - آخرین مدیر سامانهٔ فعال قابل حذف نیست؛
    - رکوردهای نظرسنجیِ ثبت‌شده توسط کاربر دست‌نخورده می‌مانند (created_by
      ستون ساده است و حذف کاربر به رکوردها کاری ندارد؛ رکوردهای قدیمی برای
      دیگران همچنان قابل مشاهده‌اند).
    """
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, detail={"message": "کاربر یافت نشد."})
    if user.id == admin.id:
        raise HTTPException(422, detail={"message": "نمی‌توانید حساب خودتان را حذف کنید."})
    if user.is_admin_level and user.is_active and _count_active_admins(db, exclude_id=user.id) == 0:
        raise HTTPException(422, detail={"message": "آخرین مدیر سامانهٔ فعال قابل حذف نیست — اول یک مدیر دیگر بسازید."})
    username = user.username
    full_name = user.full_name
    db.delete(user)
    db.commit()
    log_activity(db, None, admin, "user_delete", f"حذف کاربر {username} ({full_name})")
    return {"message": f"کاربر «{username}» حذف شد."}


@router.get("/{user_id}/password")
def view_user_password(
    user_id: int,
    request: Request,
    admin: User = Depends(api_admin),
    db: Session = Depends(get_db),
):
    """نمایش رمز کاربر به مدیر سامانه — ویژگی درخواستی کارفرما (نسخهٔ 1.17.0).

    فقط سطح «مدیر سامانه»؛ هر بار دیدن رمز در لاگ فعالیت ثبت می‌شود
    (بدون نوشتن خود رمز در لاگ). اگر رمز پیش از این نسخه تنظیم شده و هنوز
    بازنشانی نشده باشد، مقدار نامشخص برمی‌گردد — مدیر می‌تواند رمز جدید
    بگذارد و بلافاصله آن را ببیند.
    """
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, detail={"message": "کاربر یافت نشد."})
    password = decrypt_secret(getattr(user, "password_enc", "") or "")
    log_activity(
        db, request, admin, "password_viewed",
        f"مشاهدهٔ رمز کاربر {user.username} توسط مدیر",
    )
    if password is None:
        return {
            "user_id": user.id,
            "username": user.username,
            "password": None,
            "message": "رمز این کاربر قابل نمایش نیست (پیش از این نسخه تنظیم شده یا تغییرکرده است). با «بازنشانی رمز» رمز جدید بگذارید تا نمایش داده شود.",
        }
    return {
        "user_id": user.id,
        "username": user.username,
        "password": password,
        "message": "",
    }


@router.post("/{user_id}/password/reset")
def reset_and_show_password(
    user_id: int,
    request: Request,
    admin: User = Depends(api_admin),
    db: Session = Depends(get_db),
):
    """بازنشانی رمز کاربر به رمز استاندارد سامانه + نمایش فوری — نسخهٔ 1.18.0.

    خروج از بن‌بست «نامشخص»: کاربرانی که رمزشان پیش از نسخهٔ 1.17.0 عوض شده
    بود قابل بازیابی نبودند؛ حالا مدیر با یک کلیک رمز او را به rose1234
    بازنشانی می‌کند و همان لحظه رمز را می‌بیند. کاربر در ورود بعدی مجبور به
    ساختن رمز خودش است (must_change_password) — همان رفتار «بازنشانی رمز» فعلی.
    """
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, detail={"message": "کاربر یافت نشد."})
    new_password = "rose1234"
    store_user_password(user, new_password)
    user.must_change_password = True
    db.commit()
    log_activity(
        db, request, admin, "password_reset",
        f"بازنشانی رمز کاربر {user.username} به رمز یکسان برای نمایش (کاربر در ورود بعدی رمز جدید می‌سازد)",
    )
    return {
        "user_id": user.id,
        "username": user.username,
        "password": new_password,
        "message": "رمز به rose1234 بازنشانی شد؛ کاربر در ورود بعدی باید رمز جدیدی برای خودش بسازد.",
    }


# ---------- ورود گروهی کاربران از فایل اکسل (نسخهٔ 1.7.0) ----------
# منطق کامل در app/services/users_import.py — این endpoint فقط اعتبارسنجی
# ورودی‌های مدیر، خواندن فایل و ثبت لاگ را انجام می‌دهد.


@router.post("/import-excel")
async def import_users_excel(
    request: Request,
    file: UploadFile = File(...),
    level: str = Form("user"),
    role: str = Form("auto"),
    password_mode: str = Form("fixed"),
    fixed_password: str = Form("rose1234"),
    allowed_forms: str = Form(""),
    admin: User = Depends(api_admin),
    db: Session = Depends(get_db),
):
    """ساخت گروهی کاربران از فایل اکسل — هر شیت یک گروه سازمانی (سمت = نام شیت)."""
    if level not in VALID_LEVELS:
        raise HTTPException(422, detail={"message": "سطح کاربری معتبر نیست."})
    if role != ROLE_AUTO and role not in valid_role_keys(db):
        raise HTTPException(422, detail={"message": "نقش معتبر نیست."})
    if password_mode == "fixed" and len(fixed_password.strip()) < 6:
        raise HTTPException(422, detail={"message": "رمز یکسان باید حداقل ۶ نویسه باشد."})
    try:
        forms_csv = _validate_forms_csv(allowed_forms)
    except ValueError as exc:
        raise HTTPException(422, detail={"message": str(exc)})

    data = await file.read()
    try:
        result = import_users_from_bytes(
            db,
            data,
            level=level,
            role=role,
            password_mode=password_mode,
            fixed_password=fixed_password,
            forms_csv=forms_csv,
        )
    except ValueError as exc:
        raise HTTPException(422, detail={"message": str(exc)})

    created = result["created"]
    skipped = result["skipped"]
    log_activity(
        db,
        request,
        admin,
        "users_import",
        f"ورود گروهی از اکسل: {len(created)} کاربر ساخته شد، {len(skipped)} ردیف رد شد",
    )
    return {
        "message": f"{len(created)} کاربر ساخته شد؛ {len(skipped)} ردیف رد شد.",
        "created": created,
        "skipped": skipped,
        "total_rows": result["total_rows"],
    }


@router.get("/import-template")
def import_template(admin: User = Depends(api_admin)):
    """دانلود قالب نمونهٔ اکسل — همان ساختار فایل رسمی (دو شیت نمونه)."""
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    headers = ["استان", "نام و نام خانوادگی", "کد ملی", "شماره همراه", "توضیحات"]
    sample = ["تهران", "نام نمونه", "0012345678", "09121234567", "*"]
    for title in ("مسئولین اجرایی", "مدیران کلینیک"):
        ws = wb.create_sheet(title)
        ws.append(headers)
        ws.append(sample)
        ws.sheet_view.rightToLeft = True
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="users-import-template.xlsx"'},
    )

# -*- coding: utf-8 -*-
"""راه‌اندازی SQLAlchemy و نشست دیتابیس."""
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

import logging

from .config import DATABASE_URL

if DATABASE_URL.startswith("sqlite"):
    # SQLite (نصب سبک، مثلاً روی ویندوز): آرگومان‌های pool_size/max_overflow معتبر نیستند
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
else:
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """نشست دیتابیس برای هر درخواست."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ستون‌های جدید جدول surveys (فیلدهای فرم نمونه) — اگر در دیتابیس موجود نبودند
# هنگام استارت به‌صورت idempotent اضافه می‌شوند؛ داده‌های قدیمی دست‌نخورده می‌مانند.
SURVEY_NEW_COLUMNS: dict[str, str] = {
    "counselor": "VARCHAR(120) NOT NULL DEFAULT ''",
    "service_type": "VARCHAR(120) NOT NULL DEFAULT ''",
    "service_date": "VARCHAR(10) NOT NULL DEFAULT ''",
    "strengths": "TEXT NOT NULL DEFAULT ''",
    "strengths_extra": "TEXT NOT NULL DEFAULT ''",
    "improvement": "TEXT NOT NULL DEFAULT ''",
    "improvement_extra": "TEXT NOT NULL DEFAULT ''",
    "supervisor_name": "VARCHAR(120) NOT NULL DEFAULT ''",
    "supervisor_signature": "VARCHAR(255) NOT NULL DEFAULT ''",
    # بخش انتقادات و پیشنهادات — مشترک همهٔ فرم‌ها (نسخهٔ 1.9.0)
    "criticism": "TEXT NOT NULL DEFAULT ''",
    # دادهٔ اختصاصی فرم مورد حاد — JSON (نسخهٔ 1.11.0)
    "acute_data": "TEXT NOT NULL DEFAULT ''",
}


def ensure_survey_columns(target_engine) -> list[str]:
    """افزودن ستون‌های جدید جدول surveys در صورت نبود (SQLite و Postgres)."""
    added: list[str] = []
    inspector = inspect(target_engine)
    if "surveys" not in inspector.get_table_names():
        return added
    existing = {c["name"] for c in inspector.get_columns("surveys")}
    with target_engine.begin() as conn:
        for name, ddl in SURVEY_NEW_COLUMNS.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE surveys ADD COLUMN {name} {ddl}"))
                added.append(name)
    return added


# ستون‌های جدید جدول users (سطح کاربری و سطوح دسترسی) — مهاجرت خودکار idempotent
USER_NEW_COLUMNS: dict[str, str] = {
    # سطح کاربری: admin (مدیر سامانه) یا user (کاربر سامانه)
    "level": "VARCHAR(20) NOT NULL DEFAULT 'user'",
    # سطوح دسترسی «view,edit,print,export,delete,own_data» — خالی یعنی پیش‌فرض نقش
    "permissions": "TEXT NOT NULL DEFAULT ''",
    # فرم‌های مجاز کاربر «tel,individual,group» — خالی یعنی همهٔ فرم‌های فعال
    "allowed_forms": "TEXT NOT NULL DEFAULT ''",
    # مشخصات سازمانی کاربر (نسخهٔ 1.7.0 — ورود گروهی از اکسل)
    "national_id": "VARCHAR(10) NOT NULL DEFAULT ''",
    "province_name": "VARCHAR(80) NOT NULL DEFAULT ''",
    "phone": "VARCHAR(15) NOT NULL DEFAULT ''",
    "position": "VARCHAR(80) NOT NULL DEFAULT ''",
    # لایهٔ دسترسی سازمانی (نسخهٔ 1.9.0): province / department
    "access_layer": "VARCHAR(20) NOT NULL DEFAULT 'province'",
    # ادارهٔ استان — برای کاربران لایهٔ «ادارهٔ استان»
    "department": "VARCHAR(80) NOT NULL DEFAULT ''",
    "notes": "TEXT NOT NULL DEFAULT ''",
    # نسخهٔ رمزشدهٔ بازیابی‌شدنی رمز — «نمایش رمز توسط مدیر» (نسخهٔ 1.17.0)
    "password_enc": "TEXT NOT NULL DEFAULT ''",
}


def ensure_user_columns(target_engine) -> list[str]:
    """افزودن ستون‌های سطح کاربری/سطوح دسترسی به جدول users در صورت نبود.

    کاربران موجود بی‌درنگ سازگار می‌شوند: هر کس نقش admin دارد سطحش
    «مدیر سامانه» ثبت می‌شود؛ بقیه «کاربر سامانه» با دسترسی‌های پیش‌فرض نقش.
    """
    added: list[str] = []
    inspector = inspect(target_engine)
    if "users" not in inspector.get_table_names():
        return added
    existing = {c["name"] for c in inspector.get_columns("users")}
    with target_engine.begin() as conn:
        for name, ddl in USER_NEW_COLUMNS.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))
                added.append(name)
        if "level" in added:
            # کاربران قدیمیِ مدیر → سطح مدیر سامانه (یک‌بار، فقط هنگام افزودن ستون)
            conn.execute(text("UPDATE users SET level = 'admin' WHERE role = 'admin'"))
    return added


def ensure_schema_updates(target_engine) -> None:
    """همهٔ مهاجرت‌های خودکار سبک — در شروع برنامه اجرا می‌شود."""
    ensure_survey_columns(target_engine)
    ensure_user_columns(target_engine)
    ensure_form_columns(target_engine)
    ensure_v160_columns(target_engine)
    # نسخهٔ 1.15.0: تفکیک فرم تلفنی به ۱۶۰۵/نواتل در «فرم‌های مجاز» کاربران
    ensure_tel_split(target_engine)
    ensure_v170_columns(target_engine)
    ensure_v1200_columns(target_engine)
    # نسخهٔ 1.21.0: فرم تازه‌افزوده‌شده به‌صورت خودکار به «فرم‌های مجاز»
    # کاربران محدودشده اضافه می‌شود (رفع خطای «به این نوع فرم دسترسی ندارید»)
    ensure_new_forms_granted(target_engine)


# ---------- مهاجرت نسخهٔ 1.17.0 ----------
V170_NEW_COLUMNS: dict[tuple[str, str], str] = {
    # محدودهٔ مجاز کلیدهای وب‌سرویس (سند ممیزی ۳-۱) — CSV؛ خالی یعنی همهٔ مجوزها
    ("api_keys", "scopes"): "TEXT NOT NULL DEFAULT ''",
}


def ensure_v170_columns(target_engine) -> list[str]:
    """ستون‌های نسخهٔ 1.17.0 — ستون users.password_enc در ensure_user_columns اضافه می‌شود."""
    added: list[str] = []
    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    with target_engine.begin() as conn:
        for (table, name), ddl in V170_NEW_COLUMNS.items():
            if table not in tables:
                continue
            cols = {c["name"] for c in inspector.get_columns(table)}
            if name not in cols:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                added.append(f"{table}.{name}")
    return added


# ---------- مهاجرت نسخهٔ 1.6.0: قید «فقط داده‌های خودش» و فرم‌های مجاز ----------
V160_NEW_COLUMNS: dict[tuple[str, str], tuple[str, str]] = {
    # جدول، نام ستون: DDL
    ("surveys", "created_by"): ("INTEGER", ""),
}


def ensure_v160_columns(target_engine) -> list[str]:
    """ستون created_by روی surveys برای قید «فقط داده‌های خودش».

    ستون users.allowed_forms از ensure_user_columns اضافه می‌شود؛ رکوردهای
    قدیمی created_by = NULL دارند و برای همهٔ کاربران دارای مجوز مشاهده دیده
    می‌شوند تا دادهٔ قبلی از دید کاربران محدودشده حذف نشود.
    """
    added: list[str] = []
    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    with target_engine.begin() as conn:
        for (table, name), (col_type, extra) in V160_NEW_COLUMNS.items():
            if table not in tables:
                continue
            cols = {c["name"] for c in inspector.get_columns(table)}
            if name not in cols:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {col_type} {extra}"))
                added.append(f"{table}.{name}")
    return added


# ---------- مهاجرت چند-فرمی (نسخهٔ 1.4.0) ----------
FORM_NEW_COLUMNS: dict[str, tuple[str, str]] = {
    # جدول، نام ستون، DDL
    ("questions", "form_keys"): ("TEXT", "NOT NULL DEFAULT ''"),
    ("contact_options", "form_keys"): ("TEXT", "NOT NULL DEFAULT ''"),
    ("surveys", "form_key"): ("VARCHAR(20)", "NOT NULL DEFAULT 'tel'"),
}


def ensure_form_columns(target_engine) -> list[str]:
    """افزودن ستون‌های form_keys/form_key برای پشتیبانی از چند فرم.

    رکوردهای موجود دست‌نخورده می‌مانند: ردیف‌های الگوی بدون برچسب بعداً در
    tag_legacy_rows برچسب می‌خورند و رکوردهای قدیمی به فرم تلفنی تعلق می‌گیرند.
    """
    added: list[str] = []
    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    with target_engine.begin() as conn:
        for (table, name), (col_type, extra) in FORM_NEW_COLUMNS.items():
            if table not in tables:
                continue
            cols = {c["name"] for c in inspector.get_columns(table)}
            if name not in cols:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {col_type} {extra}"))
                added.append(f"{table}.{name}")
    return added


def tag_legacy_rows(target_engine) -> None:
    """برچسب‌گذاری رکوردهای نظرسنجی قدیمی که form_key ندارند — نسخهٔ 1.16.0.

    تغییر نسبت به نسخه‌های قبل: سؤال‌ها/وضعیت‌های تماسِ بی‌برچسب دیگر اینجا
    برچسب «مشترک» نمی‌گیرند — از نسخهٔ 1.16.0 هر فرم ردیف اختصاصی خودش را
    دارد و ensure_form_templates مسئول ساختن/تفکیک آن‌ها است؛ برچسب‌گذاری
    مشترک اینجا باعث می‌شد تفکیک نسخهٔ 1.16.0 در هر استارت خنثی شود.

    فقط رکوردهای نظرسنجی: اگر snapshot پاسخ‌های رکورد فقط با سؤال‌های فرم
    فردی همخوان بود و هیچ سؤال تلفنی نداشت، فردی ثبت می‌شود؛ در غیر این
    صورت تلفنی (رفع فاصلهٔ نسخه‌ای 1.2.6 تا این نسخه — idempotent).
    """
    from .seed_data.defaults import FORM_TEMPLATES

    canonical_q: dict[str, set[str]] = {
        key: {t.strip() for t in tpl["questions"]} for key, tpl in FORM_TEMPLATES.items()
    }

    with SessionLocal() as db:
        from .models import Survey, SurveyAnswer

        # رکوردهای نظرسنجی: تشخیص فرم از snapshot سؤال‌های پاسخ‌داده‌شده
        ind_texts = canonical_q.get("individual", set())
        tel_texts = canonical_q.get("tel", set())
        answer_texts: dict[int, set[str]] = {}
        for sid, txt in db.execute(select(SurveyAnswer.survey_id, SurveyAnswer.question_text)):
            if txt:
                answer_texts.setdefault(sid, set()).add(txt.strip())
        fixed = 0
        for s in db.scalars(select(Survey)).all():
            if s.form_key not in (None, "", "tel"):
                continue  # برچسب درست دارد
            texts = answer_texts.get(s.id, set())
            if texts and (texts & ind_texts) and not (texts & tel_texts):
                s.form_key = "individual"
                fixed += 1
            elif s.form_key in (None, ""):
                s.form_key = "tel"
                fixed += 1
        db.commit()
        if fixed:
            import logging

            logging.getLogger("survey.migrate").warning(
                "tag_legacy_rows: %s survey row(s) relabeled", fixed
            )


# ---------- مهاجرت نسخهٔ 1.15.0: تفکیک فرم تلفنی به ۱۶۰۵ و نواتل ----------
# کاربرانی که «فرم‌های مجاز»شان «tel» بود، حالا باید هر دو فرم جدید
# (tel1605 و navatel) را ببینند تا بعد از به‌روزرسانی چیزی از دستشان نرود.


def ensure_tel_split(target_engine) -> list[str]:
    """به‌روزرسانی idempotent ستون users.allowed_forms برای تفکیک فرم تلفنی."""
    fixed: list[str] = []
    if "users" not in inspect(target_engine).get_table_names():
        return fixed
    with SessionLocal() as db:
        from .models import User

        for u in db.scalars(select(User)).all():
            raw = (u.allowed_forms or "").strip()
            keys = [k.strip() for k in raw.split(",") if k.strip()]
            if "tel" not in keys:
                continue
            new_keys = [k for k in keys if k != "tel"]
            for k in ("tel1605", "navatel"):
                if k not in new_keys:
                    new_keys.append(k)
            u.allowed_forms = ",".join(new_keys)
            fixed.append(u.username)
        if fixed:
            db.commit()
    if fixed:
        logging.getLogger("survey.migrate").warning(
            "ensure_tel_split: %s user(s) migrated: %s", len(fixed), ", ".join(fixed[:5])
        )
    return fixed


# ---------- مهاجرت نسخهٔ 1.21.0: فرم تازه = فرم مجاز برای کاربران محدودشده ----------
# ریشهٔ گزارش کارفرما: «وقتی کاربر روی اسم فرم جدید کلیک می‌کند پیام
# {"detail":"به این نوع فرم دسترسی ندارید."} ظاهر می‌شود».
# کاربرانی که مدیر برایشان فهرست مشخصی از «فرم‌های مجاز» ثبت کرده بود، با
# افزوده‌شدن هر فرم جدید (اینجا: فرم ارزشیابی کارگاه‌های آموزشی) آن فرم را
# نمی‌دیدند؛ لینک باقیمانده در سربرگ قدیمی/کش مرورگر یا نشانی مستقیم به
# صفحهٔ ۴۰۳ JSON می‌رسید. از این نسخه هر کلید تازهٔ رجیستری به‌صورت خودکار
# به فهرست همهٔ کاربران محدودشده اضافه می‌شود تا پس از به‌روزرسانی هیچ فرمی
# از دست کسی نرود؛ مدیر هنوز می‌تواند بعداً از صفحهٔ «کاربران» آن را پس بگیرد.

# کلیدهای فرمِ شناخته‌شده تا پیش از 1.21 — مبنای نخستین اجرا؛ فقط کلیدهای
# خارج از این فهرست «تازه» شمرده می‌شوند (الان: workshop)
NEW_FORM_BASELINE_KEYS: frozenset[str] = frozenset(
    {"tel", "tel1605", "navatel", "individual", "group", "acute"}
)
# کلید حافظه در جدول app_meta — فهرست کلیدهای فرمی که تا استارت فعلی دیده‌اند
META_GRANTED_FORMS = "granted_form_keys"


def ensure_new_forms_granted(target_engine) -> list[str]:
    """افزودن خودکار فرم‌های تازه به «فرم‌های مجاز» کاربران محدودشده — idempotent.

    خروجی: فهرست «کلید,نام‌کاربری»های تغییرکرده برای لاگ استارت.
    کاربر با فهرست خالی (همهٔ فرم‌های فعال) و مدیر سامانه دست‌نخورده می‌مانند.
    """
    from .forms_registry import FORM_KEYS

    if "users" not in inspect(target_engine).get_table_names():
        return []
    registry = set(FORM_KEYS)
    changed: list[str] = []
    with SessionLocal() as db:
        from .models import AppMeta, User

        row = db.get(AppMeta, META_GRANTED_FORMS)
        seen = {k.strip() for k in (row.value or "").split(",") if k.strip()} if row else set()
        if not seen:
            # نخستین اجرا: کلیدهای پایهٔ پیش از 1.21 «دیده‌شده» فرض می‌شوند تا
            # فقط فرم‌های واقعاً جدید (الان: workshop) اعطا شود، نه همهٔ فرم‌ها
            seen = set(NEW_FORM_BASELINE_KEYS)
        new_keys = sorted(registry - seen)
        if new_keys:
            for u in db.scalars(select(User)).all():
                if u.is_admin_level:
                    continue  # مدیر همهٔ فرم‌ها را همیشه می‌بیند
                raw = [k.strip() for k in (u.allowed_forms or "").split(",") if k.strip()]
                if not raw:
                    continue  # خالی یعنی همهٔ فرم‌های فعال — فرم جدید خودکار دیده می‌شود
                missing = [k for k in new_keys if k not in raw]
                if not missing:
                    continue
                u.allowed_forms = ",".join(raw + missing)
                changed.extend(f"{k}:{u.username}" for k in missing)
            if changed:
                db.commit()
        if row is None:
            row = AppMeta(key=META_GRANTED_FORMS)
            db.add(row)
        row.value = ",".join(sorted(registry))
        db.commit()
    if changed:
        logging.getLogger("survey.migrate").warning(
            "ensure_new_forms_granted: new form key(s) %s granted to %s restricted user(s)",
            ",".join(new_keys), len({c.split(':')[1] for c in changed}),
        )
    return changed


# ---------- مهاجرت نسخهٔ 1.20.0: کد پیگیری + دادهٔ اختصاصی فرم‌ها + شناسهٔ استان کاربر ----------
V1200_NEW_COLUMNS: dict[tuple[str, str], str] = {
    # کد پیگیری یکتا و ثابت هر پاسخ (سفارش کارفرما) — برای رکوردهای قدیمی backfill می‌شود
    ("surveys", "tracking_code"): "VARCHAR(24) NOT NULL DEFAULT ''",
    # دادهٔ اختصاصی سایر فرم‌ها (JSON) — فعلاً فرم کارگاه
    ("surveys", "extra_data"): "TEXT NOT NULL DEFAULT ''",
    # شناسهٔ ثابت استان کاربر — تخصیص/فیلتر با شناسه به‌جای متن نام (سیستان و بلوچستان)
    ("users", "province_id"): "INTEGER",
}


def ensure_v1200_columns(target_engine) -> list[str]:
    """ستون‌های نسخهٔ 1.20.0 — کد پیگیری، extra_data و users.province_id."""
    added: list[str] = []
    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    with target_engine.begin() as conn:
        for (table, name), ddl in V1200_NEW_COLUMNS.items():
            if table not in tables:
                continue
            cols = {c["name"] for c in inspector.get_columns(table)}
            if name not in cols:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                added.append(f"{table}.{name}")
    return added


# ---------- نسخه‌بندی مهاجرت‌های schema (سند ممیزی ۳-۶، نسخهٔ 1.19.0) ----------
# هر تغییر ساختاری دیتابیس باید این شماره را یک واحد بالا ببرد و توضیحش را
# به SCHEMA_CHANGELOG اضافه کند. ثبت در جدول schema_version در استارت برنامه
# انجام می‌شود (record_schema_version) و healthz همین نسخه را گزارش می‌کند.
SCHEMA_VERSION = 5

SCHEMA_CHANGELOG: dict[int, str] = {
    1: "پایهٔ ساختار نسخه‌های 1.9 تا 1.15 — کاربران، نقش‌ها، فرم‌های چندگانه، مورد حاد",
    2: "نسخهٔ 1.17 — درخت سازمانی: offices، users.province_id/office_ids، surveys.office_id",
    3: "نسخه‌های 1.17/1.18 — ستون password_enc برای نمایش رمز به مدیر سامانه",
    4: "نسخهٔ 1.20 — surveys.tracking_code و extra_data (فرم کارگاه) + users.province_id",
    5: "نسخهٔ 1.21 — جدول app_meta: حافظهٔ کلیدهای فرم‌ها برای اعطای خودکار فرم تازه به کاربران محدودشده",
}


def record_schema_version() -> int:
    """ثبت idempotent نسخهٔ فعلی schema در جدول schema_version.

    فقط وقتی نسخهٔ کد از آخرین نسخهٔ ثبت‌شده جلوتر است ردیف جدید می‌سازد؛
    اجرای دوبارهٔ برنامه هیچ ردیف تکراری نمی‌سازد. خروجی: نسخهٔ ثبت‌شده.
    """
    from sqlalchemy import func as sa_func

    from .config import APP_VERSION
    from .models import SchemaVersion

    with SessionLocal() as db:
        max_v = db.scalar(sa_func.max(SchemaVersion.version)) or 0
        if SCHEMA_VERSION > max_v:
            db.add(
                SchemaVersion(
                    version=SCHEMA_VERSION,
                    app_version=APP_VERSION,
                    note=SCHEMA_CHANGELOG.get(SCHEMA_VERSION, ""),
                )
            )
            db.commit()
        return max_v if max_v > SCHEMA_VERSION else SCHEMA_VERSION


def current_schema_version() -> int:
    """آخرین نسخهٔ schema ثبت‌شده در دیتابیس (برای healthz) — بدون خطا ۰."""
    from sqlalchemy import func as sa_func

    from .models import SchemaVersion

    try:
        with SessionLocal() as db:
            return db.scalar(sa_func.max(SchemaVersion.version)) or 0
    except Exception:
        return 0

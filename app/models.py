# -*- coding: utf-8 -*-
"""مدل‌های دیتابیس سامانه نظرسنجی (PostgreSQL + SQLAlchemy).

ساختار مطابق سند اجرایی (بخش ۱۳) با ساده‌سازی نسخه اول:
- users / audit_logs / import_jobs در فاز بعدی (با فعال‌سازی نقش‌ها) اضافه می‌شود.
- پرسش‌ها و وضعیت‌های تماس قابل مدیریت از بخش «مدیریت الگوی فرم» هستند.
"""
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .constants import (
    ANALYTICS_SECTIONS,
    LAYER_LABELS,
    LAYER_PROVINCE,
    LEVEL_ADMIN,
    LEVEL_LABELS,
    PROVINCE_GROUP_ROLES,
    ROLE_ADMIN,
    ROLE_LABELS,
    effective_permissions,
    parse_permissions,
)
from .database import Base


def _now_tz() -> datetime:
    return datetime.now(timezone.utc)


class Province(Base):
    __tablename__ = "provinces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)

    counties: Mapped[list["County"]] = relationship(
        back_populates="province", cascade="all, delete-orphan", order_by="County.name"
    )


class County(Base):
    __tablename__ = "counties"
    __table_args__ = (UniqueConstraint("province_id", "name", name="uq_county_province"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    province_id: Mapped[int] = mapped_column(ForeignKey("provinces.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    province: Mapped["Province"] = relationship(back_populates="counties")


class Question(Base):
    """پرسش‌های امتیازدهی جدول نظرسنجی (قابل ویرایش از مدیریت الگوی فرم).

    form_keys مشخص می‌کند این پرسش به کدام فرم(ها) تعلق دارد
    (مثل «tel» یا «tel,individual») — هر فرم سؤال‌های خودش را دارد.
    """

    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # فرم‌های تعلق — جدا با کاما؛ خالی یعنی ردیف قدیمی که هنگام استارت برچسب می‌خورد
    form_keys: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")

    answers: Mapped[list["SurveyAnswer"]] = relationship(back_populates="question")


class ContactOption(Base):
    """وضعیت‌های تماس — متن و تعداد آن‌ها پس از دریافت فایل Word قابل اصلاح است.

    form_keys مثل سؤال‌ها: وضعیت‌های مشترک چند فرم با «tel,individual» برچسب می‌خورند.
    """

    __tablename__ = "contact_options"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # اگر False باشد، تکمیل جدول امتیازدهی الزامی نیست (مثلاً «در دسترس نبود»)
    requires_answers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # فرم‌های تعلق — جدا با کاما
    form_keys: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")


class AcuteOption(Base):
    """گزینه‌های فرم مورد حاد حضوری — نسخهٔ 1.14.0.

    تا نسخهٔ 1.13.0 فهرست «نوع خطر» و «نوع ارجاع» در کد ثابت بود؛ از این
    نسخه در جدول ذخیره می‌شود تا از صفحهٔ «مدیریت الگو» (مدیر سامانه)
    قابل ویرایش/افزودن/حذف باشد — مثل سؤال‌های بقیهٔ فرم‌ها.

    kind = «risk» (نوع خطر) یا «referral» (نوع ارجاع)؛ گزینهٔ «سایر»
    همیشه سر جایش است و بخشی از این جدول نیست.
    رکوردهای قبلی متن انتخابی را مستقل نگه می‌دارند (مثل سؤال‌ها).
    """

    __tablename__ = "acute_options"
    __table_args__ = (UniqueConstraint("kind", "text", name="uq_acute_option_kind_text"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class FormText(Base):
    """متون و برچسب‌های قابل ویرایش هر فرم — نسخهٔ 1.15.0.

    برچسب‌هایی که روی صفحهٔ ثبت و نسخهٔ چاپ فرم‌ها دیده می‌شوند (مثل
    «نام و نام خانوادگی مسئول اجرایی»، «امضای مسئول اجرایی»، عنوان بخش
    مشخصات، برچسب شماره تماس، برچسب تاریخ دریافت خدمت، عنوان بخش ۴،
    برچسب نقاط قوت، برچسب انتقادات و پیشنهادات و برچسب فیلدهای متنی
    فرم مورد حاد) از این جدول خوانده می‌شوند؛ اگر برای یک (فرم، نام)
    ردیفی نباشد، مقدار پیش‌فرض کد استفاده می‌شود — پس هیچ چیز خراب نمی‌شود.

    name کلید برچسب است (مثل supervisor_name_label) و value متن فعلی.
    """

    __tablename__ = "form_texts"
    __table_args__ = (UniqueConstraint("form_key", "name", name="uq_form_text_form_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    form_key: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")


class TemplateTombstone(Base):
    """سنگ‌قبر الگو — نسخهٔ 1.15.1.

    وقتی مدیر سامانه یک سؤال/وضعیت تماس/گزینهٔ فرم حاد را «حذف» می‌کند یا
    «متن»ش را ویرایش می‌کند، متن قبلی اینجا ثبت می‌شود تا همگام‌سازیِ خودکار
    (استارت برنامه و اسکریپت آپدیت) دیگر آن را بازسازی نکند.

    پیش از این نسخه، ensure_form_templates در هر استارت سؤال‌های رسمی را
    دوباره می‌ساخت/فعال می‌کرد و ترتیب را به‌هم می‌ریزد — نتیجه این بود که
    ویرایش/حذف/غیرفعال‌سازیِ مدیر بعد از ری‌استارت از بین می‌رفت.

    kind: «q» سؤال، «c» وضعیت تماس، یا kind گزینه‌های حاد (risk/referral/severity).
    """

    __tablename__ = "template_tombstones"
    __table_args__ = (UniqueConstraint("kind", "text", name="uq_tombstone_kind_text"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class Survey(Base):
    """رکورد اصلی هر فرم نظرسنجی."""

    __tablename__ = "surveys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(60), nullable=False)
    last_name: Mapped[str] = mapped_column(String(60), nullable=False)
    # کد ملی همیشه رشته است تا صفر ابتدایی از بین نرود
    national_code: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(15), nullable=False)

    province_id: Mapped[int] = mapped_column(ForeignKey("provinces.id"), nullable=False)
    county_id: Mapped[int] = mapped_column(ForeignKey("counties.id"), nullable=False)
    # تاریخ نظرسنجی (شمسی ورود می‌شود، به‌صورت میلادی در ستون DATE ذخیره می‌شود)
    survey_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    contact_option_id: Mapped[int | None] = mapped_column(
        ForeignKey("contact_options.id"), nullable=True
    )
    # کدام فرم ثبت این رکورد را ساخته؟ (tel / individual / ...) — رکوردهای قدیمی تلفنی‌اند
    form_key: Mapped[str] = mapped_column(String(20), nullable=False, default="tel", server_default="tel", index=True)
    # کد پیگیری یکتا و ثابت هر پاسخ ثبت‌شده — نسخهٔ 1.20.0 (متمایز از «کد فرم»
    # که شناسهٔ نوع فرم است؛ کد پیگیری شناسهٔ خودِ پاسخ است) — برای رکوردهای
    # قدیمی هنگام استارت صادر می‌شود (backfill) و دیگر تغییر نمی‌کند
    tracking_code: Mapped[str] = mapped_column(String(24), nullable=False, default="", server_default="", index=True)
    # دادهٔ اختصاصی سایر فرم‌ها (JSON) — فعلاً فرم کارگاه: عنوان کارگاه، نام استاد،
    # تاریخ و محل برگزاری و گزینه‌های «چگونه اطلاع پیدا کردید» (نسخهٔ 1.20.0)
    extra_data: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # ثبت‌کنندهٔ رکورد — برای قید «فقط داده‌های خودش»؛ رکوردهای قدیمی NULL هستند
    # و برای همهٔ کاربران دارای مجوز مشاهده دیده می‌شوند
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    # ── فیلدهای فرم نمونه (همه اختیاری؛ برای رکوردهای قدیمی رشتهٔ خالی) ──
    # مشاور
    counselor: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    # نوع خدمت
    service_type: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    # تاریخ دریافت خدمت (شمسی، به‌صورت متن استاندارد ۱۴۰۵/۰۵/۱۰)
    service_date: Mapped[str] = mapped_column(String(10), nullable=False, default="", server_default="")
    # نقاط قوت مشاوره تلفنی (خط اول و خط ادامه)
    strengths: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    strengths_extra: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # پیشنهاد بهبود (خط اول و خط ادامه)
    improvement: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    improvement_extra: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # کارشناس نظارت حرفه‌ای: نام و امضا
    supervisor_name: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    supervisor_signature: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")
    # انتقادات و پیشنهادات — بخش مشترک همهٔ فرم‌ها (نسخهٔ 1.9.0)
    criticism: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # دادهٔ اختصاصی فرم مورد حاد (نسخهٔ 1.11.0) — JSON شامل سن، نشانی، نوع خطر،
    # نوع ارجاع، شدت و فوریت و فیلدهای متنی؛ برای بقیهٔ فرم‌ها رشتهٔ خالی
    acute_data: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now_tz
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now_tz, onupdate=_now_tz
    )

    province: Mapped["Province"] = relationship()
    county: Mapped["County"] = relationship()
    contact_option: Mapped["ContactOption | None"] = relationship()
    answers: Mapped[list["SurveyAnswer"]] = relationship(
        back_populates="survey",
        cascade="all, delete-orphan",
        order_by="SurveyAnswer.question_id",
        lazy="selectin",
    )


class SurveyAnswer(Base):
    """پاسخ هر پرسش — حداکثر یک پاسخ برای هر پرسش در هر فرم.

    متن پرسش هنگام ثبت به‌صورت snapshot ذخیره می‌شود تا ویرایش یا تغییر
    بعدیِ متن الگو، معنای پاسخ‌های قدیمی را تغییر ندهد (بخش ۸ سند).
    """

    __tablename__ = "survey_answers"
    __table_args__ = (UniqueConstraint("survey_id", "question_id", name="uq_survey_question"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id"), nullable=False, index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    value_label: Mapped[str] = mapped_column(String(20), nullable=False)
    value_score: Mapped[int] = mapped_column(Integer, nullable=False)

    survey: Mapped["Survey"] = relationship(back_populates="answers")
    question: Mapped["Question"] = relationship(back_populates="answers")


class User(Base):
    """کاربر سامانه با سطح کاربری، نقش و سطوح دسترسی.

    - سطح کاربری دو حالت دارد: «مدیر سامانه» (دسترسی کامل حتی به مدیریت
      کاربران/الگو/کلیدها/لاگ) و «کاربر سامانه» (فقط بر اساس نقش و دسترسی‌ها).
    - نقش‌ها: مدیر، کارشناس نظرسنجی، ورود داده، ناظر حرفه‌ای، گزارش‌گیر،
      مشاهده‌گر — هر نقش یک بستهٔ پیش‌فرض از سطوح دسترسی دارد.
    - سطوح دسترسی (کاما جدا در ستون permissions): فقط خواندنی، ثبت و ویرایش،
      چاپ، خروجی اکسل، حذف رکورد. اگر خالی باشد دسترسی‌های پیش‌فرض نقش اعمال
      می‌شود تا کاربران موجود پس از به‌روزرسانی بدون تغییر رفتار کنند.
    - رمز به‌صورت PBKDF2-SHA256 ذخیره می‌شود (بدون وابستگی بیرونی).
    - auth_source برای اتصال آینده به SSO است: «local» یعنی رمز داخلی؛
      بعداً می‌تواند «sso» شود بدون تغییر ساختار جداول.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # نسخهٔ رمزشدهٔ بازیابی‌شدنی رمز — برای «نمایش رمز توسط مدیر» (نسخهٔ 1.17.0).
    # خالی یعنی رمز پیش از این نسخه تنظیم شده و هنوز بازنشانی نشده است.
    password_enc: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="viewer")
    # سطح کاربری: admin (مدیر سامانه) یا user (کاربر سامانه)
    level: Mapped[str] = mapped_column(String(20), nullable=False, default="user", server_default="user")
    # سطوح دسترسی به‌صورت «view,edit,print,export,delete» — خالی یعنی پیش‌فرض نقش
    permissions: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # فرم‌های مجاز برای این کاربر به‌صورت «tel,individual» — خالی یعنی همهٔ فرم‌های فعال
    allowed_forms: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # ── مشخصات سازمانی کاربر (نسخهٔ 1.7.0 — ورود گروهی از اکسل) ──
    # کد ملی رشته است تا صفر ابتدایی از بین نرود؛ برای کاربران اکسل، نام کاربری هم هست
    national_id: Mapped[str] = mapped_column(String(10), nullable=False, default="", server_default="")
    # استان محل خدمت کاربر — متن آزاد (مثل «آذربایجان غربی»)، نه کلید خارجی جدول استان‌ها
    province_name: Mapped[str] = mapped_column(String(80), nullable=False, default="", server_default="")
    # شناسهٔ ثابت استان کاربر — نسخهٔ 1.20.0: تخصیص و فیلتر بر اساس شناسهٔ ثابت
    # انجام می‌شود نه متن نام استان (سفارش کارفرما؛ ریشهٔ مشکل فرم‌های
    # سیستان و بلوچستان). خالی یعنی هنوز از province_name پر نشده —
    # در استارت و هنگام استفاده خودکار پر می‌شود.
    province_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    phone: Mapped[str] = mapped_column(String(15), nullable=False, default="", server_default="")
    # سمت / گروه سازمانی — از نام شیت اکسل گرفته می‌شود («مسئولین اجرایی»، «مدیران کلینیک»)
    position: Mapped[str] = mapped_column(String(80), nullable=False, default="", server_default="")
    # لایهٔ دسترسی سازمانی (نسخهٔ 1.9.0): province = سطح استان، department = ادارهٔ استان
    # قواعد «کدام فرم برای کدام لایه دیده شود» در جدول form_access نگه‌داری می‌شود
    access_layer: Mapped[str] = mapped_column(String(20), nullable=False, default=LAYER_PROVINCE, server_default=LAYER_PROVINCE)
    # ادارهٔ استان — فقط برای کاربران لایهٔ «ادارهٔ استان» (مثل تربیت بدنی، انتشارات و…)
    department: Mapped[str] = mapped_column(String(80), nullable=False, default="", server_default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # اگر True باشد، کاربر تا تغییر رمز به هیچ صفحه‌ای جز تغییر رمز راه ندارد
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auth_source: Mapped[str] = mapped_column(String(20), nullable=False, default="local")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now_tz)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def has_recoverable_password(self) -> bool:
        """آیا رمزِ بازیابی‌شدنی ذخیره شده؟ (برای نمایش دکمه در جدول کاربران)"""
        return bool(getattr(self, "password_enc", ""))

    # ---------- خصوصیات کمکی برای API و قالب‌ها ----------

    @property
    def is_admin_level(self) -> bool:
        """مدیر سامانه — همهٔ بخش‌ها؛ سازگار با کاربران قدیمی که فقط role دارند."""
        return self.level == LEVEL_ADMIN or self.role == ROLE_ADMIN

    @property
    def is_province_group(self) -> bool:
        """گروه‌های استانی — مسئول اجرایی و مدیر کلینیک (نسخهٔ 1.14.0).

        این دو نقش بخش‌های تحلیلی مرکزی (انتقادات/استخراج/داشبورد) را
        نمی‌بینند؛ مدیر سامانه همیشه مستثنا است.
        """
        return self.role in PROVINCE_GROUP_ROLES and not self.is_admin_level

    def can_access_section(self, key: str) -> bool:
        """اجازهٔ ورود به یک بخش ناوبری — برای بخش‌های تحلیلی نسخهٔ 1.14.0.

        کلیدهای شناخته‌شده: criticisms / extract / dashboard. کلیدهای دیگر
        (یا فرم‌ها) بدون محدودیت هستند تا این متد در آینده هم بی‌ضرر بماند.
        """
        if key not in ANALYTICS_SECTIONS:
            return True
        return not self.is_province_group

    @property
    def role_label(self) -> str:
        rr = getattr(self, "_role_row", None)
        if rr is not None:
            return rr.name
        return ROLE_LABELS.get(self.role, self.role)

    @property
    def level_label(self) -> str:
        return LEVEL_LABELS.get(self.level, self.level)

    @property
    def access_layer_label(self) -> str:
        return LAYER_LABELS.get(self.access_layer, self.access_layer)

    @property
    def allowed_form_keys(self) -> list[str]:
        """فهرست فرم‌های مجاز کاربر از ستون CSV — خالی یعنی همه."""
        return [k.strip() for k in (self.allowed_forms or "").split(",") if k.strip()]

    @property
    def permission_keys(self) -> list[str]:
        """فهرست دسترسی‌های صریح ذخیره‌شده برای این کاربر."""
        return parse_permissions(self.permissions)

    @property
    def effective_permissions(self) -> list[str]:
        """دسترسی‌های نهایی — با نقش تعریف‌شده در جدول roles یا پیش‌فرض ثابت‌ها."""
        rr = getattr(self, "_role_row", None)
        role_perms = parse_permissions(rr.permissions) if rr is not None else None
        return effective_permissions(self.level, self.role, self.permissions, role_perms)

    def has_perm(self, perm: str) -> bool:
        return perm in self.effective_permissions


class Role(Base):
    """نقش کاربران — قابل تعریف توسط مدیر سامانه (نسخهٔ 1.6.0).

    نقش‌های سیستمی شش‌گانه در استارت برنامه seed می‌شوند و قابل حذف نیستند؛
    مدیر می‌تواند نقش سفارشی بسازد، ویرایش کند و به کاربران نسبت دهد.
    کلید نقش روی ستون role جدول users ذخیره می‌شود:
      - نقش‌های سیستمی: کلیدهای قدیمی (admin, operator, data_entry, ...)
      - نقش‌های سفارشی: کلید خودکار «role_<id>»
    """

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # کلید یکتا که در ستون role جدول users ذخیره می‌شود
    key: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    # نام نمایشی نقش
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    # سطح پیشنهادی کاربر برای این نقش: admin یا user
    level: Mapped[str] = mapped_column(String(20), nullable=False, default="user", server_default="user")
    # دسترسی‌های پیش‌فرض نقش — خالی یعنی فقط خواندنی
    permissions: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now_tz)


class FormAccess(Base):
    """قواعد دیده‌شدن هر فرم در دو لایهٔ سازمانی — نسخهٔ 1.9.0.

    لایهٔ «سطح استان» (مسئولین استانی) و لایهٔ «ادارهٔ استان» (واحدهای تابعه).
    مدیر سامانه این قواعد را از صفحهٔ «سطح دسترسی فرم‌ها» تنظیم می‌کند:
    برای برخی فرم‌ها فقط سطح استان ببیند و برای برخی دیگر ادارات استان هم.
    پیش‌فرض هر دو True است تا پس از به‌روزرسانی رفتار کاربران موجود تغییر نکند.
    """

    __tablename__ = "form_access"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    form_key: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    visible_to_province: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    visible_to_department: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ApiKey(Base):
    """کلیدهای وب‌سرویس برای سیستم‌های دیگر — هر سیستم یک کلید جداگانه.

    فقط هش SHA-256 کلید ذخیره می‌شود؛ کلید کامل فقط هنگام ساخت یک‌بار نمایش
    داده می‌شود.

    نسخهٔ 1.17.0 (سند ممیزی — یافتهٔ بحرانی ۳-۱): ستون scopes محدودهٔ
    مجاز هر کلید را مشخص می‌کند — «read_surveys» (فهرست/الگو)،
    «read_details» (جزئیات رکورد)، «create_survey» (ثبت) و
    «read_dashboard» (آمار). خالی یعنی همهٔ مجوزها (سازگاری کلیدهای قدیمی).
    """

    __tablename__ = "api_keys"

    SCOPE_READ_SURVEYS = "read_surveys"
    SCOPE_READ_DETAILS = "read_details"
    SCOPE_CREATE_SURVEY = "create_survey"
    SCOPE_READ_DASHBOARD = "read_dashboard"

    SCOPE_LABELS: dict[str, str] = {
        "read_surveys": "خواندن فهرست نظرسنجی‌ها و الگو",
        "read_details": "مشاهدهٔ جزئیات هر رکورد",
        "create_survey": "ثبت نظرسنجی جدید",
        "read_dashboard": "مشاهدهٔ آمار داشبورد",
    }

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    key_prefix: Mapped[str] = mapped_column(String(12), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # محدودهٔ مجاز — CSV؛ خالی یعنی همهٔ مجوزها (کلیدهای قدیمی)
    scopes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now_tz)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def scope_keys(self) -> list[str]:
        return [s.strip() for s in (self.scopes or "").split(",") if s.strip()]

    def allows(self, scope: str) -> bool:
        """کلیدِ بدون محدوده همه‌چیز؛ کلیدِ محدودشده فقط مجوزهای خودش."""
        keys = self.scope_keys
        return not keys or scope in keys


class ActivityLog(Base):
    """لاگ فعالیت‌ها (چه‌کسی، چه‌زمانی، چه‌کرد) — برای مدیر قابل مشاهده."""

    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # نام کاربری جدا از کلید خارجی ذخیره می‌شود تا حذف کاربر، لاگ را خراب نکند
    username: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ip: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now_tz, index=True)


class SchemaVersion(Base):
    """نسخهٔ schema دیتابیس — یافتهٔ سند ممیزی ۳-۶ (نسخهٔ 1.19.0).

    هر گام مهاجرتیِ نسخه‌دار در استارت برنامه اینجا ثبت می‌شود تا مدیر و
    ممیز بدانند دیتابیس سرور دقیقاً در کدام نسخهٔ ساختار است؛ healthz هم
    همین نسخه را گزارش می‌کند. idempotent — فقط نسخهٔ جدیدتر ثبت می‌شود.
    """

    __tablename__ = "schema_version"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    app_version: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now_tz)


class AppMeta(Base):
    """کلید/مقدارهای داخلی برنامه — حافظهٔ مهاجرت‌های سبک.

    نسخهٔ 1.21.0: کلیدهای فرمِ رجیستری در هر استارت اینجا ثبت می‌شود تا فرم
    «تازه‌افزوده‌شده» از فرم‌های قبلی تشخیص داده شود و به‌صورت خودکار به
    «فرم‌های مجاز» کاربران محدودشده هم اضافه گردد؛ وگرنه کاربری که فهرست
    مشخصی از فرم‌ها داشت، فرم جدید را نمی‌دید و با پیام خام
    «به این نوع فرم دسترسی ندارید» روبه‌رو می‌شد (گزارش کارفرما).
    """

    __tablename__ = "app_meta"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now_tz, onupdate=_now_tz
    )

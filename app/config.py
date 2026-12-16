# -*- coding: utf-8 -*-
"""پیکربندی سامانه نظرسنجی — تنظیمات از متغیر محیطی خوانده می‌شود."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # survey-system/

APP_TITLE = "سامانه نظرسنجی‌ها"
# نسخهٔ برنامه — در healthz و متن به‌روزرسانی نمایش داده می‌شود تا بعد از هر
# به‌روزرسانی بتوان مطمئن شد نسخهٔ جدید واقعاً روی سرور است.
# (از نسخهٔ 1.13.0 فوتر صفحهٔ ورود دیگر نسخه را نشان نمی‌دهد — درخواست کاربر)
APP_VERSION = "1.20.0"
ORG_NAME = os.environ.get("SURVEY_ORG_NAME", "راه زندگی")
LOGO_URL = os.environ.get("SURVEY_LOGO_URL", "/app/static/logo/logo.png")

# کد فرم — در سربرگ نسخهٔ چاپی کنار تاریخ نمایش داده می‌شود
# پیش‌فرض: کد فرم فایل نمونه (RS-PS-09-01). برای تغییر: در run-server.bat
# خط «set SURVEY_FORM_CODE=کد_مورد_نظر» را اضافه کنید
FORM_CODE = os.environ.get("SURVEY_FORM_CODE", "RS-PS-09-01")

# دیتابیس — به‌صورت پیش‌فرض PostgreSQL محلی
DATABASE_URL = os.environ.get(
    "SURVEY_DATABASE_URL",
    "postgresql+psycopg2://survey:survey@127.0.0.1:5432/surveydb",
)

# منطقه زمانی رسمی سامانه
TZ_NAME = "Asia/Tehran"

# مسیر پایهٔ همهٔ صفحات و APIها (برای سازگاری با پروکسی گیت‌وی)
APP_PREFIX = "/app"

# نشانی خودِ سرویس برای رندر PDF (نمای چاپ از همین سرور خوانده می‌شود)
SELF_BASE_URL = os.environ.get("SURVEY_SELF_URL", "http://127.0.0.1:3030")

# حداکثر اندازه فایل‌های ورودی (بایت) — برای سازگاری آینده
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

# ── نسخهٔ 1.17.0 ──
# ثبت‌نام عمومی («کاربر جدید هستید؟») — پیش‌فرض خاموش؛ این سامانه داخلی است و
# حساب کاربران را مدیر سامانه می‌سازد (نکتهٔ امنیتی سند ممیزی).
# برای بازکردن ثبت‌نام عمومی: در run-server خط «set SURVEY_ALLOW_SIGNUP=1»
SIGNUP_ENABLED = os.environ.get("SURVEY_ALLOW_SIGNUP", "0") in ("1", "true", "yes", "on")

# محدودسازی تلاش ورود: حداکثر تلاش ناموفق در پنجرهٔ زمانی، به‌ازای هر
# (نام کاربری + IP). قفل دائمی نداریم تا یک اداره پشت NAT بی‌دلیل قفل نشود.
LOGIN_MAX_FAILURES = int(os.environ.get("SURVEY_LOGIN_MAX_FAILURES", "8"))
LOGIN_WINDOW_SECONDS = int(os.environ.get("SURVEY_LOGIN_WINDOW", "300"))

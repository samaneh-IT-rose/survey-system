# -*- coding: utf-8 -*-
"""همگام‌سازی الگوی فرم‌ها هنگام آپدیت — نسخهٔ 1.15.1.

تغییر مهم نسبت به نسخه‌های قبل: این اسکریپت دیگر «تنظیمات مدیر» را
بازنویسی نمی‌کند. فقط سؤال‌ها/وضعیت‌های تماس رسمیِ «کاملاً غایب» را اضافه
می‌کند (مثلاً سؤال‌های رسمیِ جدیدِ همین نسخه). یعنی:

  - سؤال‌هایی که مدیر حذف کرده — دوباره ساخته نمی‌شوند (سنگ‌قبر).
  - سؤال‌هایی که مدیر ویرایش کرده — همان متن جدید می‌ماند و متن رسمی
    به‌صورت ردیف تکراری برنمی‌گردد.
  - سؤال‌هایی که مدیر غیرفعال کرده — دوباره فعال نمی‌شوند.
  - ترتیبِ تغییر‌یافتهٔ مدیر حفظ می‌شود.
  - سؤال‌های اضافه‌شده توسط مدیر (مثلاً از Word) — غیرفعال یا حذف نمی‌شوند.

اجرا روی سرور ویندوز:
    cd C:\\survey-system
    venv\\Scripts\\python scripts\\update_template.py
نیازی به ری‌استارت سرویس نیست (استارت برنامه هم همین همگام‌سازیِ امن را انجام می‌دهد).
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "SURVEY_DATABASE_URL",
    f"sqlite:///{ROOT.as_posix()}/data/survey.db",
)

from app.database import SessionLocal  # noqa: E402
from app.services.acute import ensure_acute_options  # noqa: E402
from app.services.form_template import ensure_form_templates  # noqa: E402


def main() -> int:
    db = SessionLocal()
    try:
        ensure_form_templates(db)
        ensure_acute_options(db)
        db.commit()
        print("✔ بررسی الگو انجام شد — سؤال‌ها و تنظیمات شما (ویرایش/حذف/ترتیب) دست‌نخورده ماند؛ فقط سؤال‌های رسمیِ غایب اضافه شد.")
        return 0
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print(f"خطا: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())

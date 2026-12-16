# -*- coding: utf-8 -*-
"""امنیت: هش رمز عبور (PBKDF2-SHA256) و کوکی سشن امضاشده.

- فقط از کتابخانه استاندارد پایتون استفاده می‌شود تا نصب روی سرور ایران
  به هیچ پکیج بیرونی (مثل passlib/bcrypt) وابسته نباشد.
- کلید امضای سشن یک‌بار ساخته و در data/secret.key ذخیره می‌شود؛
  به همین دلیل کوکی‌ها پس از ری‌استارت سرویس معتبر می‌مانند.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from pathlib import Path

from ..config import BASE_DIR

SESSION_COOKIE = "survey_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600  # یک هفته
PBKDF2_ITERATIONS = 120_000

_secret_path = BASE_DIR / "data" / "secret.key"


def get_secret_key() -> str:
    """کلید امضا را می‌خواند؛ اگر نبود می‌سازد (فقط بار اول)."""
    try:
        _secret_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    if _secret_path.exists():
        try:
            key = _secret_path.read_text(encoding="ascii").strip()
            if len(key) >= 32:
                return key
        except OSError:
            pass
    key = secrets.token_hex(32)
    try:
        _secret_path.write_text(key, encoding="ascii")
        try:
            _secret_path.chmod(0o600)  # فقط مالک بخواند — لینوکس؛ در ویندوز بی‌اثر (سند ممیزی بخش secrets)
        except OSError:
            pass
    except OSError:
        # اگر نوشتن ممکن نبود، کلید موقت این فرایند استفاده می‌شود
        pass
    return key


# ---------- نرمال‌سازی ورودیِ ورود (نسخهٔ 1.17.0) ----------

# ارقام فارسی/عربی → لاتین — برای نام کاربری (کد ملی) که کاربر با کیبورد
# فارسی تایپ کرده و سامانه باید همان حساب را پیدا کند
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# نیم‌فاصله و کاراکترهای کنترلی جهت متن — در نام کاربری باید حذف شوند
_ZWNJ_RE = re.compile(r"[\u200c\u200f\u200e\u200b]")


def normalize_username(value: str) -> str:
    """نام کاربری ورودی را برای مقایسه یکدست می‌کند.

    ارقام فارسی/عربی به لاتین، نیم‌فاصله حذف، فاصلهٔ دو طرف و حروف بزرگ
    لاتین به کوچک — کاربرانی که کد ملی را با ارقام فارسی می‌زنند هم وارد
    می‌شوند (شکایت «نام کاربری و رمز درست است ولی وارد نمی‌شوم»).
    """
    s = (value or "").translate(FA_DIGITS)
    s = _ZWNJ_RE.sub("", s)
    return s.strip().lower()


def username_candidates(value: str) -> list[str]:
    """همهٔ گونه‌های نام کاربری برای جست‌وجو در دیتابیس — نسخهٔ 1.20.0.

    ریشهٔ «بعضی کاربران نمی‌توانند وارد شوند»: اگر نام کاربری (کد ملی) هنگام
    ورود گروهی/دستی به‌صورت عدد خوانده شده بود، صفر ابتدایی در دیتابیس
    از بین رفته است (مثل 123456789 به‌جای 0123456789). کاربر با کد کامل
    (با صفر) تایپ می‌کند و حسابش پیدا نمی‌شد. حالا همهٔ تفسیرهای منطقی
    آزمایش می‌شود: عین ورودی، بدون صفرهای ابتدایی، و تکمیل به ۱۰ رقم.
    """
    norm = normalize_username(value)
    out: list[str] = []
    if not norm:
        return out
    if norm not in out:
        out.append(norm)
    if norm.isdigit():
        stripped = norm.lstrip("0")
        if stripped and stripped not in out:
            out.append(stripped)  # دیتابیس صفر ابتدایی را از دست داده است
        padded = norm.zfill(10)
        if padded not in out:
            out.append(padded)  # ورودی بدون صفر؛ دیتابیس با صفر کامل
    return out


# چیدمان استاندارد کیبورد فارسی ویندوز — هر نویسهٔ فارسی روی کدام کلید لاتین است.
# اگر کاربر با چیدمان فارسی رمز لاتین (مثل rose1234) را تایپ کند، خروجی
# «قخثس۱۲۳» می‌شود؛ با همین نقشه می‌توانیم ورودی را به لاتین برگردانیم و
# رمز درست را تشخیص دهیم (شکایت «رمز درست می‌زنم ولی وارد نمی‌شود» روی PC).
_FA_TO_EN_LAYOUT = str.maketrans({
    "ض": "q", "ص": "w", "ث": "e", "ق": "r", "ف": "t",
    "غ": "y", "ع": "u", "ه": "i", "خ": "o", "ح": "p",
    "ش": "a", "س": "s", "ی": "d", "ب": "f", "ل": "g",
    "ا": "h", "ت": "j", "ن": "k", "م": "l",
    "ظ": "z", "ط": "x", "ز": "c", "ر": "v", "ذ": "b",
    "د": "n", "پ": "m", "ژ": "c", "آ": "h",
    "ي": "d", "ك": "l", "ئ": "y", "ؤ": "o", "أ": "h", "إ": "h", "ة": "i",
})


def password_variants(password: str) -> list[str]:
    """همهٔ تفسیرهای منطقی رمزِ تایپ‌شده برای آزمایش ورود — به ترتیب:
    ۱) عین ورودی  ۲) با ارقام فارسی→لاتین  ۳) با برگرداندن چیدمان فارسی به لاتین.
    فقط وقتی تفسیر اصلی نخورد گزینه‌های بعدی آزمایش می‌شوند؛ رمزهای واقعاً
    فارسی هم دست‌نخورده آزمایش می‌شوند و چیزی خراب نمی‌شود.
    """
    raw = password or ""
    variants = [raw]
    digits_fixed = raw.translate(FA_DIGITS)
    if digits_fixed != raw:
        variants.append(digits_fixed)
    layout_fixed = digits_fixed.translate(_FA_TO_EN_LAYOUT)
    if layout_fixed not in variants:
        variants.append(layout_fixed)
    return variants


# ---------- رمز عبور ----------

def hash_password(password: str) -> str:
    """خروجی: pbkdf2_sha256$iterations$salt_hex$hash_hex"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("pbkdf2_sha256$"):
        return False
    try:
        _, iters, salt, expected = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters)
        )
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, TypeError):
        return False


# ---------- توکن سشن ----------

def make_session_token(user_id: int) -> str:
    expires = int(time.time()) + SESSION_TTL_SECONDS
    payload = f"{user_id}:{expires}"
    sig = hmac.new(get_secret_key().encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def read_session_token(token: str | None) -> int | None:
    """شناسهٔ کاربر را برمی‌گرداند؛ توکن نامعتبر یا منقضی → None."""
    if not token:
        return None
    parts = token.split(":")
    if len(parts) != 3:
        return None
    try:
        uid, expires, sig = parts
        payload = f"{uid}:{expires}"
        expected = hmac.new(
            get_secret_key().encode(), payload.encode(), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        if int(expires) < time.time():
            return None
        return int(uid)
    except (ValueError, TypeError):
        return None


# ---------- توکن «مشاهده به‌عنوان استان» (نسخهٔ 1.20.0 — سفارش کارفرما) ----------
# مدیر سامانه به‌جای ورود با نام کاربری/رمز کاربر استان (که کاربر را مجبور به
# تغییر رمز می‌کرد)، با یک کوکی امضاشدهٔ فقط‌خواندنی پنل استان را می‌بیند.
# توکن شامل (شناسهٔ مدیر، شناسهٔ کاربر هدف، زمان انقضا) است؛ رمز کاربر هدف
# هیچ تغییری نمی‌کند و پایان دسترسی هم در لاگ فعالیت ثبت می‌شود.

VIEWAS_COOKIE = "survey_viewas"
VIEWAS_TTL_SECONDS = 4 * 3600  # حداکثر ۴ ساعت در هر بار مشاهده


def make_viewas_token(admin_id: int, target_id: int) -> str:
    expires = int(time.time()) + VIEWAS_TTL_SECONDS
    payload = f"{admin_id}:{target_id}:{expires}"
    sig = hmac.new(get_secret_key().encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def read_viewas_token(token: str | None) -> dict | None:
    """(admin_id، target_id) اگر توکن معتبر و داخل مهلت باشد؛ وگرنه None."""
    if not token:
        return None
    parts = token.split(":")
    if len(parts) != 4:
        return None
    try:
        admin_id, target_id, expires, sig = parts
        payload = f"{admin_id}:{target_id}:{expires}"
        expected = hmac.new(
            get_secret_key().encode(), payload.encode(), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        if int(expires) < time.time():
            return None
        return {"admin_id": int(admin_id), "target_id": int(target_id)}
    except (ValueError, TypeError):
        return None


# ---------- کلید API ----------

def generate_api_key() -> tuple[str, str, str]:
    """کلید جدید می‌سازد؛ خروجی: (کلید کامل، هش، پیشوند)."""
    raw = secrets.token_hex(24)  # 48 نویسه
    key = f"sk_{raw}"
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    key_prefix = key[:10]
    return key, key_hash, key_prefix


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# ---------- رمزِ بازیابی‌شدنی برای مدیر (نسخهٔ 1.17.0) ----------
# مدیر سامانه باید بتواند رمز کاربران را «ببیند» (درخواست مستقیم کارفرما).
# برای این کار نسخهٔ رمزشده‌شدهٔ رمز (نه هش) در ستون users.password_enc
# نگه داشته می‌شود — رمزنگاری جریانی با کلید مشتق‌شده از data/secret.key،
# فقط با کتابخانهٔ استاندارد پایتون (بدون وابستگی بیرونی) و با کد احراز
# (HMAC) تا خرابی یا دستکاریِ داده → None برگردد نه رمز اشتباه.

_ENC_PREFIX = "enc1"
_ENC_BLOCK = 32  # اندازه بلوک keystream (بایت)


def _enc_key() -> bytes:
    return hashlib.sha256(b"survey-password-recovery-v1" + get_secret_key().encode()).digest()


def encrypt_secret(plain: str) -> str:
    """متن رمز را رمزنگاری می‌کند؛ خروجی: enc1$nonce$body$tag"""
    key = _enc_key()
    nonce = secrets.token_bytes(16)
    data = (plain or "").encode("utf-8")

    def keystream(idx: int) -> bytes:
        return hmac.new(key, nonce + idx.to_bytes(8, "big"), hashlib.sha256).digest()

    out = bytearray()
    i = 0
    while i < len(data):
        chunk = data[i:i + _ENC_BLOCK]
        block = keystream(i // _ENC_BLOCK)
        out.extend(bytes(a ^ b for a, b in zip(chunk, block)))
        i += _ENC_BLOCK
    tag = hmac.new(key, bytes(out), hashlib.sha256).digest()[:16]
    return f"{_ENC_PREFIX}${nonce.hex()}${bytes(out).hex()}${tag.hex()}"


def decrypt_secret(token: str | None) -> str | None:
    """متن رمزشده را برمی‌گرداند؛ دادهٔ خراب/جعلی → None."""
    if not token:
        return None
    try:
        scheme, nonce_hex, body_hex, tag_hex = str(token).split("$")
        if scheme != _ENC_PREFIX:
            return None
        key = _enc_key()
        body = bytes.fromhex(body_hex)
        expected = hmac.new(key, body, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(expected, bytes.fromhex(tag_hex)):
            return None
        nonce = bytes.fromhex(nonce_hex)

        def keystream(idx: int) -> bytes:
            return hmac.new(key, nonce + idx.to_bytes(8, "big"), hashlib.sha256).digest()

        out = bytearray()
        i = 0
        while i < len(body):
            chunk = body[i:i + _ENC_BLOCK]
            block = keystream(i // _ENC_BLOCK)
            out.extend(bytes(a ^ b for a, b in zip(chunk, block)))
            i += _ENC_BLOCK
        return bytes(out).decode("utf-8")
    except (ValueError, TypeError):
        return None


def store_user_password(user, password: str) -> None:
    """رمز کاربر را هم هش و هم نسخهٔ رمزشدهٔ بازیابی‌شدنی ذخیره می‌کند.

    همهٔ نقاط تغییر رمز سامانه (ثبت‌نام، تغییر رمز، بازنشانی مدیر، seed،
    bootstrap) باید از همین تابع استفاده کنند تا «نمایش رمز توسط مدیر»
    همیشه به‌روز باشد.
    """
    user.password_hash = hash_password(password)
    try:
        user.password_enc = encrypt_secret(password)
    except Exception:
        # اگر رمزنگاری به هر دلیلی نشد، ورود همچنان کار می‌کند
        user.password_enc = ""

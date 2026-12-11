#!/bin/bash
# تست نسخهٔ 1.17.0 — مجموعهٔ رفع ایرادهای گزارش‌شده:
#  ۱) کهگیلویه و بویراحمد: تطبیق نرم نام استان → لیست شهرستان‌ها و ثبت فرم کار می‌کند
#  ۲) سیستان و بلوچستان/خراسان جنوبی: ناهمسانی املا (ي عربی و …) هم درست می‌شود (heal)
#  ۳) ورود: ارقام فارسی در نام کاربری، رمز با چیدمان کیبورد فارسی، محدودسازی تلاش ناموفق
#  ۴) نمایش رمز کاربران به مدیر (رمز بازیابی‌شدنی + لاگ password_viewed)
#  ۵) محدودهٔ مجاز کلیدهای وب‌سرویس (scopes) — سند ممیزی
#  ۶) ثبت‌نام عمومی خاموش + گارد Same-Origin + healthz با کنترل دیتابیس
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
VPY=/home/z/my-project/venv/bin/python3
PORT=3011
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_v1170.db"
export SURVEY_SELF_URL="http://127.0.0.1:$PORT"
export SURVEY_ADMIN_PASSWORD="admin123"
LOG="$APP_DIR/logs/test-server-v1170.log"

PASS=0; FAIL=0
chk() { local name="$1" expect="$2" got="$3"
  if [ "$got" = "$expect" ]; then echo "  PASS $name ($got)"; PASS=$((PASS+1));
  else echo "  FAIL $name — انتظار $expect، دریافت $got"; FAIL=$((FAIL+1)); fi }
has() { local name="$1" hay="$2" needle="$3"
  if echo "$hay" | grep -q "$needle"; then echo "  PASS $name"; PASS=$((PASS+1));
  else echo "  FAIL $name — «$needle» پیدا نشد"; FAIL=$((FAIL+1)); fi }
nothas() { local name="$1" hay="$2" needle="$3"
  if echo "$hay" | grep -q "$needle"; then echo "  FAIL $name — «$needle» نباید باشد ولی هست"; FAIL=$((FAIL+1));
  else echo "  PASS $name"; PASS=$((PASS+1)); fi }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

boot() {
  $VPY -m uvicorn app.main:app --host 127.0.0.1 --port $PORT --log-level warning >> "$LOG" 2>&1 &
  SRV=$!
  for i in $(seq 1 40); do
    [ "$(code http://127.0.0.1:$PORT/app/login 2>/dev/null)" = "200" ] && return 0
    sleep 0.5
  done
  echo "FAIL: server did not start"; exit 1
}
stop() { kill $SRV 2>/dev/null; wait $SRV 2>/dev/null; sleep 1; }

B="http://127.0.0.1:$PORT/app"

echo "== 0) دیتابیس تازه + بوت =="
rm -f data/test_v1170.db
rm -f "$LOG"
boot
H=$(curl -s http://127.0.0.1:$PORT/healthz)
# نسخه باید ≥ 1.17.0 باشد (مجموعه در برابر نسخه‌های بعدی هم اجرا می‌شود)
V17=$(echo "$H" | $VPY -c 'import json,sys; v=json.load(sys.stdin)["version"]; a=[int(x) for x in v.split(".")]; print("ok" if a>=[1,17,0] else v)')
chk "healthz نسخهٔ ≥ 1.17.0" "ok" "$V17"
chk "healthz کنترل دیتابیس" "ok" "$(echo "$H" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["database"])')"

echo "== 1) ورود مدیر (bootstrap با متغیر محیطی — رمز دیگر در کد/لاگ نیست) =="
CA=/tmp/v1170_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"
chk "ورود مدیر" "200" "$(code -b "$CA" "$B/users")"
nothas "لاگ سرور رمز اولیه را ندارد (سند ممیزی ۳-۲)" "$(cat "$LOG" 2>/dev/null || echo '')" "admin123"

echo "== 2) seed کاربران رسمی + idempotent =="
SEED_OUT=$($VPY -m app.seed_users 2>&1 | grep 'کاربر ساخته شد' | head -1)
has "seed: ۴۱ کاربر ساخته شد" "$SEED_OUT" "41 کاربر ساخته شد"
SEED_OUT2=$($VPY -m app.seed_users 2>&1 | grep 'کاربر ساخته شد' | head -1)
has "seed دوباره: همه تکراری (۰ ساخته)" "$SEED_OUT2" "0 کاربر ساخته شد"

echo "== 3) ری‌استارت: heal نام استان‌ها + backfill رمز بازیابی‌شدنی =="
stop; boot
KOHGI_ID=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.province_name.contains('کهگیلویه'))).first()
    print(u.id if u else 'none')
EOF
)
KOHGI_UNAME=$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    u = db.get(User, $KOHGI_ID)
    print(u.username)
EOF
)
chk "نام استان کاربر کهگیلویه به املای رسمی یکدست شد (heal)" "کهگیلویه و بویراحمد" "$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    print(db.get(User, $KOHGI_ID).province_name)
EOF
)"
SIST_ID=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.province_name.contains('سیستان'))).first()
    print(u.id if u else 'none')
EOF
)
chk "نام استان کاربر سیستان رسمی است" "سیستان و بلوچستان" "$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    print(db.get(User, $SIST_ID).province_name)
EOF
)"

echo "== 4) ورود کاربر کهگیلویه: لیست استان/شهرستان و ثبت فرم کار می‌کند =="
CU=/tmp/v1170_kohgi.txt; rm -f "$CU"
LOC=$(curl -s -c "$CU" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=$KOHGI_UNAME&password=rose1234")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CU" -c "$CU" -o /dev/null -X POST "$B/change-password" --data "current_password=rose1234&new_password=Kohgi#2026&new_password2=Kohgi#2026"
PROVS=$(curl -s -b "$CU" "$B/api/provinces")
chk "کاربر استانی فقط یک استان می‌بیند" "1" "$(echo "$PROVS" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')"
chk "استان او با املای رسمی است" "کهگیلویه و بویراحمد" "$(echo "$PROVS" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["name"])')"
KPID=$(echo "$PROVS" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
NCOUNT=$(curl -s -b "$CU" "$B/api/counties?province_id=$KPID" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')
chk "لیست شهرستان‌های کهگیلویه باز می‌شود (۱۶ شهرستان)" "16" "$NCOUNT"

echo "== 5) ثبت فرم توسط کاربر کهگیلویه (قبلاً ۴۰۳ همیشگی می‌گرفت) =="
NCODE=$($VPY -c "
import sys; sys.path.insert(0, '.')
from app.utils.national_code import make_valid_national_code
print(make_valid_national_code('123456789'))")
QIDS=$(curl -s -b "$CA" "$B/api/template/questions?form=tel1605" | $VPY -c "
import json,sys
qs=[q['id'] for q in json.load(sys.stdin) if q['is_active']]
print(json.dumps([{'question_id': i, 'value': 'زیاد'} for i in qs]))")
CID=$(curl -s -b "$CU" "$B/api/counties?province_id=$KPID" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
COID=$(curl -s -b "$CA" "$B/api/template/contact-options?form=tel1605" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
PAYLOAD=$($VPY -c "
import json, sys
answers = json.loads('''$QIDS''')
print(json.dumps({
  'form_key': 'tel1605', 'first_name': 'زهرا', 'last_name': 'کهگیلویه‌ای',
  'national_code': '$NCODE', 'phone': '09121234567',
  'province_id': $KPID, 'county_id': $CID, 'survey_date': '1405/08/10',
  'contact_option_id': $COID, 'answers': answers,
}, ensure_ascii=False))")
CRESP=$(curl -s -b "$CU" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$PAYLOAD")
chk "ثبت فرم کاربر استانی موفق است" "yes" "$(echo "$CRESP" | $VPY -c "
import json,sys
d = json.load(sys.stdin)
print('yes' if d.get('id') else 'no')")"

echo "== 6) ناهمسانی املا: «سيستان» با ي عربی هم healed و کار می‌کند =="
$VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    u = db.get(User, $SIST_ID)
    u.province_name = 'سيستان و بلوچستان'  # ی عربی — شبیه دیتابیس‌های قدیمی
    db.commit()
EOF
stop; boot
chk "بعد از ری‌استارت: ي عربی به ی فارسی رسمی برگشت (heal)" "سیستان و بلوچستان" "$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    print(db.get(User, $SIST_ID).province_name)
EOF
)"
SU=/tmp/v1170_sist.txt; rm -f "$SU"
SUNAME=$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.models import User
print(db.get(__import__('app.models', fromlist=['User']).User, $SIST_ID).username) if False else None
with SessionLocal() as db:
    from sqlalchemy import select
    print(db.scalars(select(User.username).where(User.id == $SIST_ID)).first())
EOF
)
LOC=$(curl -s -c "$SU" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data-urlencode "username=$SUNAME" --data "password=rose1234")
echo "$LOC" | grep -q "change-password" && curl -s -b "$SU" -c "$SU" -o /dev/null -X POST "$B/change-password" --data "current_password=rose1234&new_password=Sist#2026&new_password2=Sist#2026"
SPID=$(curl -s -b "$SU" "$B/api/provinces" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
SCOUNT=$(curl -s -b "$SU" "$B/api/counties?province_id=$SPID" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')
chk "لیست شهرستان‌های سیستان و بلوچستان باز می‌شود (۳۷ شهرستان)" "37" "$SCOUNT"

echo "== 7) نام استان ناشناخته: بدون ۴۰۳، فهرست خالی روشن =="
UNK_ID=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.role == 'exec_manager')).first()
    u.province_name = 'استان خیالی ناموجود'
    db.commit()
    print(u.id)
EOF
)
UU=/tmp/v1170_unk.txt; rm -f "$UU"
UUNAME=$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    print(db.scalars(select(User.username).where(User.id == $UNK_ID)).first())
EOF
)
LOC=$(curl -s -c "$UU" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=$UUNAME&password=rose1234")
echo "$LOC" | grep -q "change-password" && curl -s -b "$UU" -c "$UU" -o /dev/null -X POST "$B/change-password" --data "current_password=rose1234&new_password=Unk#2026&new_password2=Unk#2026"
chk "counties برای نام ناشناخته: ۲۰۰ و خالی (نه ۴۰۳)" "[]" "$(curl -s -b "$UU" "$B/api/counties?province_id=1")"

echo "== 8) ورود: ارقام فارسی در نام کاربری + رمز با چیدمان فارسی =="
FA_USERNAME=$($VPY - <<EOF
s = "$KOHGI_UNAME"
table = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
print(s.translate(table))
EOF
)
CU2=/tmp/v1170_fa.txt; rm -f "$CU2"
LOC=$(curl -s -c "$CU2" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data-urlencode "username=$FA_USERNAME" --data-urlencode "password=Kohgi#2026")
chk "ورود با نام کاربری ارقام فارسی" "yes" "$(echo "$LOC" | grep -q '/app' && echo yes || echo no)"
# رمز rose1234 تایپ‌شده با چیدمان کیبورد فارسی = «قخسث۱۲۳۴» (r→ق o→خ s→س e→ث)
FRESH_ID=$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    used = [$KOHGI_ID, $SIST_ID, $UNK_ID]
    for u in db.scalars(select(User)).all():
        if u.username != 'admin' and u.id not in used and u.must_change_password:
            print(u.id); break
EOF
)
FRESH_NAME=$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    print(db.scalars(select(User.username).where(User.id == $FRESH_ID)).first())
EOF
)
CU3=/tmp/v1170_layout.txt; rm -f "$CU3"
LOC=$(curl -s -c "$CU3" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data-urlencode "username=$FRESH_NAME" --data-urlencode "password=قخسث۱۲۳۴")
chk "ورود با رمز rose1234 تایپ‌شده با چیدمان فارسی (قخسث۱۲۳۴)" "yes" "$(echo "$LOC" | grep -q 'change-password' && echo yes || echo no)"
LOGS_LAYOUT=$(curl -s -b "$CA" "$B/api/logs?per_page=100")
has "لاگ: ورود با اصلاح چیدمان ثبت شد" "$LOGS_LAYOUT" "چیدمان"

echo "== 9) محدودسازی تلاش ناموفق ورود =="
RATENAME=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.username != 'admin')).first()
    print(u.username)
EOF
)
for i in $(seq 1 8); do
  curl -s -o /dev/null -X POST "$B/login" --data "username=$RATENAME&password=wrongpass$i"
done
chk "بعد از ۸ تلاش ناموفق: ۴۲۹ با پیام روشن" "429" "$(code -X POST "$B/login" --data "username=$RATENAME&password=wrongpass9")"

echo "== 10) نمایش رمز کاربران به مدیر + لاگ + پوشش backfill =="
PWR=$(curl -s -b "$CA" "$B/api/users/$KOHGI_ID/password")
chk "رمز کاربر کهگیلویه برای مدیر دیده می‌شود" "Kohgi#2026" "$(echo "$PWR" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["password"])')"
chk "کاربر عادی اجازهٔ دیدن رمز ندارد (۴۰۳)" "403" "$(code -b "$CU" "$B/api/users/$KOHGI_ID/password")"
LOGS=$(curl -s -b "$CA" "$B/api/logs?per_page=100")
has "لاگ password_viewed ثبت شد" "$LOGS" "password_viewed"
# backfill: کاربری که رمزش هنوز rose1234 است — رمزش دیده می‌شود
SEED_USER=$($VPY - <<EOF
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from sqlalchemy import select
from app.models import User
with SessionLocal() as db:
    used = [$KOHGI_ID, $SIST_ID, $UNK_ID, $FRESH_ID]
    for u in db.scalars(select(User)).all():
        if u.username != 'admin' and u.id not in used:
            print(u.id); break
EOF
)
chk "backfill: رمز seed‌شدهٔ دست‌نخورده (rose1234) قابل نمایش است" "rose1234" "$(curl -s -b "$CA" "$B/api/users/$SEED_USER/password" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["password"])')"

echo "== 11) محدودهٔ مجاز کلیدهای وب‌سرویس (سند ممیزی ۳-۱) =="
KEY_RO=$(curl -s -b "$CA" -X POST "$B/api/keys" -H 'Content-Type: application/json' -d '{"name":"فقط-خواندنی","scopes":["read_surveys"]}')
RO_KEY=$(echo "$KEY_RO" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["key"])')
chk "کلید فقط‌خواندنی: فهرست نظرسنجی ۲۰۰" "200" "$(code -H "X-API-Key: $RO_KEY" "$B/api/v1/surveys?per_page=1")"
chk "کلید فقط‌خواندنی: جزئیات رکورد ۴۰۳" "403" "$(code -H "X-API-Key: $RO_KEY" "$B/api/v1/surveys/1")"
chk "کلید فقط‌خواندنی: ثبت نظرسنجی ۴۰۳" "403" "$(code -H "X-API-Key: $RO_KEY" -X POST "$B/api/v1/surveys" -H 'Content-Type: application/json' -d '{}')"
chk "کلید فقط‌خواندنی: داشبورد ۴۰۳" "403" "$(code -H "X-API-Key: $RO_KEY" "$B/api/v1/dashboard")"
KEY_ALL=$(curl -s -b "$CA" -X POST "$B/api/keys" -H 'Content-Type: application/json' -d '{"name":"بدون-محدوده"}')
ALL_KEY=$(echo "$KEY_ALL" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["key"])')
chk "کلید قدیمی بدون scopes: همهٔ مجوزها (سازگاری)" "200" "$(code -H "X-API-Key: $ALL_KEY" "$B/api/v1/dashboard")"
chk "کلید قدیمی: جزئیات رکورد ۲۰۰" "200" "$(code -H "X-API-Key: $ALL_KEY" "$B/api/v1/surveys/1")"
KEY_ID=$(echo "$KEY_RO" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["record"]["id"])')
curl -s -b "$CA" -o /dev/null -X PATCH "$B/api/keys/$KEY_ID" -H 'Content-Type: application/json' -d '{"is_active": false}'
chk "کلید غیرفعال: ۴۰۱" "401" "$(code -H "X-API-Key: $RO_KEY" "$B/api/v1/surveys")"

echo "== 12) ثبت‌نام عمومی خاموش + گارد Same-Origin =="
chk "ثبت‌نام عمومی: ۴۰۳ با پیام مدیر" "403" "$(code "$B/signup")"
chk "صفحهٔ ورود لینک ثبت‌نام ندارد" "no" "$(curl -s "$B/login" | $VPY -c "
import sys
html = sys.stdin.read()
print('no' if '/signup\"' not in html and \"href='\" + '/app/signup' not in html else 'yes')")"
chk "POST با Origin بیگانه: ۴۰۳" "403" "$(code -X POST "$B/login" -H "Origin: http://evil.example.com" --data "username=x&password=y")"
chk "POST با Origin خود سرور: پاسخ عادی (۴۰۱ نه ۴۰۳)" "401" "$(code -X POST "$B/login" -H "Origin: http://127.0.0.1:$PORT" --data "username=x&password=y")"

stop
echo ""
echo "==== نتیجهٔ 1.17.0: $PASS PASS / $FAIL FAIL ===="
[ "$FAIL" = "0" ] || exit 1

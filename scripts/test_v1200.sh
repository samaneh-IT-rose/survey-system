#!/bin/bash
# تست نسخهٔ 1.20.0 — هشت بند سفارش کارفرما:
#  ۱) ورود کاربران: کد ملی بدون صفر ابتدایی در دیتابیس + ورود با کد کامل،
#     رد رمز نامعتبر، بدون ثبت رمز در لاگ
#  ۲) سیستان و بلوچستان: شناسهٔ ثابت استان + املاهای متفاوت + لیست شهرستان‌ها
#  ۳+۴) فرم ارزشیابی کارگاه‌های آموزشی + انتقادات اختیاری (ثبت/اعتبارسنجی/چاپ)
#  ۵) کد پیگیری یکتا و ثابت برای همهٔ فرم‌ها + backfill پاسخ‌های قبلی
#  ۶) مشاهده به‌عنوان استان (فقط‌خواندنی + بدون تغییر رمز + ثبت لاگ)
#  ۷) رمز عبور/بازنشانی به‌جای نمایش رمز + دیدن رمز فعلی/جدید
#  ۸) صفحهٔ ورود جدید (عنوان بیرون کادر + دکمهٔ ‎#E77F8F‎)
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
VPY=/home/z/my-project/venv/bin/python3
PORT=3015
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_v1200.db"
export SURVEY_SELF_URL="http://127.0.0.1:$PORT"
export SURVEY_ADMIN_PASSWORD="admin123"
LOG="$APP_DIR/logs/test-server-v1200.log"

PASS=0; FAIL=0
chk() { local name="$1" expect="$2" got="$3"
  if [ "$got" = "$expect" ]; then echo "  PASS $name ($got)"; PASS=$((PASS+1));
  else echo "  FAIL $name — انتظار $expect، دریافت $got"; FAIL=$((FAIL+1)); fi }
has() { local name="$1" hay="$2" needle="$3"
  if echo "$hay" | grep -q "$needle"; then echo "  PASS $name"; PASS=$((PASS+1));
  else echo "  FAIL $name — «$needle» پیدا نشد"; FAIL=$((FAIL+1)); fi }
nohas() { local name="$1" hay="$2" needle="$3"
  if echo "$hay" | grep -q "$needle"; then echo "  FAIL $name — «$needle» نباید باشد ولی هست"; FAIL=$((FAIL+1));
  else echo "  PASS $name"; PASS=$((PASS+1)); fi }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
jqv() { echo "$1" | $VPY -c "import json,sys; d=json.load(sys.stdin); print($2)"; }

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
rm -f data/test_v1200.db
rm -f "$LOG"
boot
H=$(curl -s http://127.0.0.1:$PORT/healthz)
chk "healthz نسخهٔ فعلی (بند ۸ — صفحهٔ ورود با تصویر برند)" "1.21.0" "$(echo "$H" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["version"])')"
chk "healthz نسخهٔ schema ≥ 4 (بند ۳-۶)" "yes" "$(echo "$H" | $VPY -c 'import json,sys; print("yes" if int(json.load(sys.stdin)["schema"]) >= 4 else "no")')"

echo "== 1) ورود مدیر =="
CA=/tmp/v1200_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"
chk "صفحهٔ کاربران برای مدیر باز است" "200" "$(code -b "$CA" "$B/users")"

echo "== 2) بند ۱ — ورود کاربر با کد ملیِ بدون صفرِ ذخیره‌شده =="
NCODE=$("$VPY" -c "
import sys; sys.path.insert(0, '.')
from app.utils.national_code import make_valid_national_code
print(make_valid_national_code('123456789'))")   # کد کامل با صفر ابتدایی؟ بسته به رقم کنترل
NCODE=$("$VPY" -c "
import sys; sys.path.insert(0, '.')
from app.utils.national_code import make_valid_national_code
c = make_valid_national_code('123456789')
print(c if c.startswith('0') else make_valid_national_code('023456789'))")
BROKEN="${NCODE#0}"   # همان کد بدون صفر ابتدایی — مثل دیتابیسِ خرابِ اکسل عددی
curl -s -b "$CA" -X POST "$B/api/users" -H "Content-Type: application/json" -d "{\"username\":\"$BROKEN\",\"full_name\":\"کاربر صفر\",\"password\":\"Zero#2026\",\"role\":\"operator\",\"level\":\"user\",\"must_change_password\":false,\"national_id\":\"$NCODE\"}" > /dev/null
CU=/tmp/v1200_zero.txt; rm -f "$CU"
LOC=$(curl -s -c "$CU" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=$NCODE&password=Zero#2026")
chk "ورود با کد کامل (با صفر) به حسابِ بدون‌صفر" "yes" "$(echo "$LOC" | grep -q 'change-password\|/app/$\|/app\b' && echo yes || echo no)"
chk "ورود با رمز نامعتبر همچنان رد می‌شود (401)" "401" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "$B/login" --data "username=$NCODE&password=WrongPass1")"
nohas "رمز عبور هرگز در لاگ فعالیت نوشته نشده" "$(cat "$LOG" 2>/dev/null; $VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import ActivityLog
with SessionLocal() as db:
    for r in db.scalars(select(ActivityLog)).all():
        print(r.detail)
EOF
)" "Zero#2026"

echo "== 3) بند ۲ — سیستان و بلوچستان با املاهای متفاوت =="
# کاربر با املای عربی/جداشدنیِ نام استان
curl -s -b "$CA" -X POST "$B/api/users" -H "Content-Type: application/json" -d '{"username":"sistanuser","full_name":"کاربر سیستان","password":"Sis#2026x","role":"operator","level":"user","must_change_password":false,"province_name":"سيستان و بلوچستان"}' > /dev/null
CS=/tmp/v1200_sistan.txt; rm -f "$CS"
LOC=$(curl -s -c "$CS" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=sistanuser&password=Sis#2026x")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CS" -c "$CS" -o /dev/null -X POST "$B/change-password" --data "current_password=Sis#2026x&new_password=Sist#2026&new_password2=Sist#2026"
PROVS=$(curl -s -b "$CS" "$B/api/provinces")
chk "فهرست استان‌ها فقط استان خودش است" "1" "$(echo "$PROVS" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')"
SID=$(echo "$PROVS" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
chk "املای عربی به استان رسمی سیستان و بلوچستان رسید" "yes" "$($VPY -c "
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.username=='sistanuser')).first()
    print('yes' if u.province_name == 'سیستان و بلوچستان' and (u.province_id or 0) == $SID else 'no')")"
NCNT=$(curl -s -b "$CS" "$B/api/counties?province_id=$SID" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')
chk "لیست شهرستان‌های سیستان باز می‌شود" "yes" "$([ "$NCNT" -gt 0 ] && echo yes || echo no)"
# کاربر با املای ناقص «بلوچستان و سیستان» هم به همان استان می‌رسد (تطبیق شامل)
MATCH=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.services.geo import find_province_by_name
with SessionLocal() as db:
    p = find_province_by_name(db, "بلوچستان و سیستان")
    p2 = find_province_by_name(db, "سیستان")
    print("yes" if p and "سیستان" in p.name and p2 and "سیستان" in p2.name else "no")
EOF
)
chk "املاهای ناقص/جابه‌جا هم به استان درست می‌رسند" "yes" "$MATCH"

echo "== 4) بند ۳+۴ — فرم ارزشیابی کارگاه + انتقادات اختیاری =="
FORMS=$(curl -s -b "$CS" "$B/api/surveys" -o /dev/null -w '%{http_code}')
WQ=$(curl -s -b "$CA" "$B/api/template/questions?form=workshop" | $VPY -c 'import json,sys; qs=[q for q in json.load(sys.stdin) if q["is_active"]]; print(len(qs))')
chk "۱۵ سؤال رسمی کارگاه در الگو ساخته شد" "15" "$WQ"
chk "منوی فرم کارگاه برای کاربر استان باز است" "200" "$(code -b "$CS" "$B/form/workshop")"
WPAGE=$(curl -s -b "$CS" "$B/form/workshop")
has "صفحهٔ ثبت کارگاه عنوان رسمی دارد" "$WPAGE" "فرم ارزشیابی کارگاه‌های آموزشی"
has "گزینه‌های عالی/خوب/متوسط/ضعیف" "$WPAGE" "عالی"
has "سؤال اطلاع‌رسانی با گزینهٔ پوستر" "$WPAGE" "پوستر"
has "بخش انتقادات و پیشنهادات اختیاری" "$WPAGE" "انتقادات و پیشنهادات"
WANS=$($VPY -c "
import sys, json; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.services.form_template import questions_for_form
with SessionLocal() as db:
    qs = questions_for_form(db, 'workshop')
    print(json.dumps([{'question_id': q.id, 'value': 'عالی' if i % 2 == 0 else 'خوب'} for i, q in enumerate(qs)]))")
CID2=$(curl -s -b "$CS" "$B/api/counties?province_id=$SID" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
WKEY=$($VPY -c "
import sys, json, os; sys.path.insert(0, '.')
os.environ['WANS'] = '''$WANS'''
from app.database import SessionLocal
from app.services.form_template import questions_for_form
with SessionLocal() as db:
    qs = questions_for_form(db, 'workshop')
print(os.environ['WKEY'])" 2>/dev/null || true)
WPAYLOAD=$($VPY -c "
import json, os, sys; sys.path.insert(0, '.')
wans = json.loads('''$WANS''')
print(json.dumps({
  'form_key': 'workshop',
  'province_id': int('$SID'), 'county_id': int('$CID2'),
  'survey_date': '1405/09/20',
  'extra_data': {'workshop_title': 'کارگاه آشنایی با جدیدترین یافته‌های روان‌شناسی', 'professor_name': 'دکتر آزمون', 'workshop_date': '1405/09/15', 'workshop_location': 'سالن اجتماعات ادارهٔ کل', 'info_source': ['سایت', 'پوستر']},
  'criticism': 'پیشنهاد می‌شود کارگاه‌های بیشتری در استان‌ها برگزار شود. ' + 'متن طولانی برای آزمون بدون بریدگی. ' * 6,
  'answers': wans,
}, ensure_ascii=False))")
WRESP=$(curl -s -b "$CS" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$WPAYLOAD")
WID=$(echo "$WRESP" | $VPY -c "import json,sys; d=json.load(sys.stdin); print(d.get('id') or 0)")
WCODE=$(echo "$WRESP" | $VPY -c "import json,sys; d=json.load(sys.stdin); print(d.get('tracking_code') or '')")
chk "ثبت فرم کارگاه موفق" "yes" "$([ "$WID" -gt 0 ] && echo yes || echo no)"
chk "کد پیگیری در پاسخ ثبت موفق آمده" "yes" "$(echo "$WCODE" | grep -q '^TR-' && echo yes || echo no)"
# ثبت بدون پاسخ همهٔ سؤال‌ها → ۴۲۲
WPART=$($VPY -c "
import json, sys; sys.path.insert(0, '.')
wans = json.loads('''$WANS''')
print(json.dumps({
  'form_key': 'workshop', 'province_id': int('$SID'), 'county_id': int('$CID2'),
  'survey_date': '1405/09/20',
  'extra_data': {'workshop_title': 'کارگاه نیمه‌کاره', 'professor_name': 'دکتر دوم', 'workshop_date': '1405/09/15', 'workshop_location': 'تهران', 'info_source': []},
  'answers': wans[:3],
}, ensure_ascii=False))")
chk "ثبت با جدول ناقص رد می‌شود (422)" "422" "$(curl -s -o /dev/null -w '%{http_code}' -b "$CS" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$WPART")"
# ثبت بدون انتقادات → پذیرفته (اختیاری)
WNOCTRL=$($VPY -c "
import json, sys; sys.path.insert(0, '.')
wans = json.loads('''$WANS''')
print(json.dumps({
  'form_key': 'workshop', 'province_id': int('$SID'), 'county_id': int('$CID2'),
  'survey_date': '1405/09/21',
  'extra_data': {'workshop_title': 'کارگاه دوم بدون انتقاد', 'professor_name': 'دکتر سوم', 'workshop_date': '1405/09/16', 'workshop_location': 'مشهد', 'info_source': ['اساتید']},
  'answers': wans,
}, ensure_ascii=False))")
WRESP2=$(curl -s -b "$CS" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$WNOCTRL")
chk "فرم بدون انتقادات هم ثبت می‌شود" "yes" "$(echo "$WRESP2" | $VPY -c "import json,sys; print('yes' if json.load(sys.stdin).get('id') else 'no')")"
WID2=$(echo "$WRESP2" | $VPY -c "import json,sys; print(json.load(sys.stdin)['id'])")

echo "== 5) بند ۵ — کد پیگیری: یکتا، ثابت، backfill =="
chk "دو پاسخ کد یکسان ندارند" "yes" "$([ "$WCODE" != "$(echo "$WRESP2" | $VPY -c "import json,sys; print(json.load(sys.stdin)['tracking_code'])")" ] && echo yes || echo no)"
WREC=$(curl -s -b "$CS" "$B/api/surveys/$WID")
chk "مشاهدهٔ مجدد کد را عوض نمی‌کند" "$WCODE" "$(echo "$WREC" | $VPY -c "import json,sys; print(json.load(sys.stdin)['tracking_code'])")"
PRINT=$(curl -s -b "$CS" "$B/print/$WID")
has "کد پیگیری در نسخهٔ چاپ/PDF هست" "$PRINT" "$WCODE"
has "عنوان کارگاه در چاپ هست" "$PRINT" "کارگاه آشنایی با جدیدترین یافته‌های روان‌شناسی"
has "انتقادات در چاپ کامل است (بدون بریدگی)" "$PRINT" "پیشنهاد می‌شود کارگاه‌های بیشتری"
has "گزینهٔ اطلاع‌رسانی تیک‌خورده در چاپ" "$PRINT" 'checked> سایت'
has "گروه رادیوی هر سؤال در چاپ جدا است (q15)" "$PRINT" 'name="q15"'
# backfill پاسخ قدیمی tel1605 بدون کد (مثل رکوردهای قبل از 1.20)
LEGACY=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.models import Survey
from app.services.tracking import backfill_tracking_codes
with SessionLocal() as db:
    n0 = db.query(Survey).filter(Survey.tracking_code == '').count()
    n = backfill_tracking_codes(db)
    with SessionLocal() as db2:
        n1 = db2.query(Survey).filter(Survey.tracking_code == '').count()
        print(f"{n0}|{n}|{n1}")
EOF
)
chk "backfill: هیچ پاسخ بدون کد نمانده (idempotent)" "yes" "$(echo "$LEGACY" | awk -F'|' '{print ($1 >= 0 && $3 == 0) ? "yes" : "no"}')"

echo "== 6) بند ۶ — مشاهده به‌عنوان استان =="
SU_ID=$(curl -s -b "$CA" "$B/api/users" | $VPY -c 'import json,sys; print([u["id"] for u in json.load(sys.stdin) if u["username"]=="sistanuser"][0])')
VSTART=$(curl -s -b "$CA" -c "$CA" -X POST "$B/viewas/start" -H 'Content-Type: application/json' -d "{\"user_id\": $SU_ID}")
chk "شروع مشاهده به‌عنوان استان" "yes" "$(echo "$VSTART" | grep -q 'redirect' && echo yes || echo no)"
DASH=$(curl -s -b "$CA" "$B/records")
has "نوار مشاهده در صفحات دیده می‌شود" "$DASH" "مشاهدهٔ پنل استان"
chk "در حالت مشاهده POST رد می‌شود (403)" "403" "$(curl -s -o /dev/null -w '%{http_code}' -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d '{}')"
chk "در حالت مشاهده GET باز است" "200" "$(code -b "$CA" "$B/records")"
curl -s -b "$CA" -c "$CA" -o /dev/null -w '%{http_code}' -X POST "$B/viewas/end" > /dev/null
chk "پایان مشاهده → بازگشت به پنل مدیر" "200" "$(code -b "$CA" "$B/users")"
LOGIMP=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import ActivityLog
with SessionLocal() as db:
    acts = [r.action for r in db.scalars(select(ActivityLog)).all()]
    print(f"{'yes' if 'impersonation_start' in acts and 'impersonation_end' in acts else 'no'}")
EOF
)
chk "شروع و پایان مشاهده در لاگ ثبت شده" "yes" "$LOGIMP"
# کاربر استان با همان رمز قبلی وارد می‌شود و پیام تغییر رمز نمی‌گیرد
CU2=/tmp/v1200_sistan2.txt; rm -f "$CU2"
LOC=$(curl -s -c "$CU2" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=sistanuser&password=Sis#2026x")
chk "کاربر استان بعد از مشاهده با رمز فعلی وارد می‌شود (بدون تغییر اجباری)" "yes" "$(echo "$LOC" | grep -q 'change-password' && echo no || echo yes)"
# کاربر عادی نمی‌تواند حالت مشاهده را شروع کند
chk "کاربر عادی اجازهٔ شروع مشاهده ندارد (403)" "403" "$(curl -s -o /dev/null -w '%{http_code}' -b "$CU2" -X POST "$B/viewas/start" -H 'Content-Type: application/json' -d "{\"user_id\": 1}")"

echo "== 7) بند ۷ — رمز عبور/بازنشانی به‌جای نمایش رمز =="
PWR=$(curl -s -b "$CA" "$B/api/users/$SU_ID/password")
chk "رمز فعلی کاربر برای مدیر نمایش داده می‌شود" "Sis#2026x" "$(echo "$PWR" | $VPY -c "import json,sys; print(json.load(sys.stdin)['password'])")"
PRS=$(curl -s -b "$CA" -X POST "$B/api/users/$SU_ID/password/reset" -H 'Content-Type: application/json' -d '{}')
chk "ارسال درخواست بازنشانی: رمز جدید نمایش داده می‌شود" "rose1234" "$(echo "$PRS" | $VPY -c "import json,sys; print(json.load(sys.stdin)['password'])")"
MUST=$($VPY -c "
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.username=='sistanuser')).first()
    print('yes' if u.must_change_password else 'no')")
chk "بعد از بازنشانی، کاربر در ورود بعدی رمز جدید می‌سازد" "yes" "$MUST"
nohas "رمز در لاگ فعالیت نوشته نشده (بند ۱ و ۷)" "$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import ActivityLog
with SessionLocal() as db:
    for r in db.scalars(select(ActivityLog)).all():
        print((r.detail or '') + ' ' + (r.action or ''))
EOF
)" "rose1234"
# UI: دکمهٔ «نمایش رمز» حذف و «ارسال درخواست بازنشانی رمز» جایگزین شده
UHTML=$(curl -s -b "$CA" "$B/users")
nohas "دکمهٔ قدیمی «نمایش رمز» از پنل حذف شده" "$UHTML" "نمایش رمز کاربر"
has "دکمهٔ جدید «ارسال درخواست بازنشانی رمز» هست" "$UHTML" "ارسال درخواست بازنشانی رمز"

echo "== 8) بند ۸ — صفحهٔ ورود جدید =="
L=$(curl -s "$B/login")
has "عنوان «سامانه نظرسنجی» بالای کادر" "$L" 'lg-title">سامانه نظرسنجی'
has "کادر هلالی جدید" "$L" "lg-frame"
nohas "لوگو از بالای کادر حذف شده (برند داخل کادر نیست)" "$L" 'lf-brand'
has "لوگوی پایین کادر هلالی باقی است" "$L" "lg-brandfoot"
has "1.20.1 — خودِ تصویر برند کارفرما در صفحهٔ ورود به‌کار رفته" "$L" "login-card.jpg"
nohas "بازسازی SVG قبلی حذف شده (تصویر عین طرح جایگزین شده)" "$L" 'lgDome'
CSS=$(cat app/static/css/styles.css)
has "رنگ دقیق دکمهٔ ورود ‎#E77F8F‎" "$CSS" 'background: #E77F8F !important'
has "متن دکمه با کنتراست تیره" "$CSS" 'color: #3D1A22'
has "کادر بدون حاشیهٔ CSS (خودِ کادر داخل تصویر برند است)" "$CSS" 'بدون حاشیهٔ CSS'

echo "== 9) رگرسیون — ثبت فرم تلفنی و کد پیگیری =="
curl -s -b "$CA" -X POST "$B/api/users" -H "Content-Type: application/json" -d '{"username":"opuser","full_name":"کاربر ثبت","password":"Op#2026xx","role":"operator","level":"user","must_change_password":false,"province_name":"خراسان رضوی"}' > /dev/null
CO=/tmp/v1200_op.txt; rm -f "$CO"
LOC=$(curl -s -c "$CO" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=opuser&password=Op#2026xx")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CO" -c "$CO" -o /dev/null -X POST "$B/change-password" --data "current_password=Op#2026xx&new_password=Opx#2026&new_password2=Opx#2026"
PKP=$(curl -s -b "$CO" "$B/api/provinces" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
PCK=$(curl -s -b "$CO" "$B/api/counties?province_id=$PKP" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
TQIDS=$(curl -s -b "$CA" "$B/api/template/questions?form=tel1605" | $VPY -c "
import json,sys
qs=[q['id'] for q in json.load(sys.stdin) if q['is_active']]
print(json.dumps([{'question_id': i, 'value': 'زیاد'} for i in qs]))")
TCOID=$(curl -s -b "$CA" "$B/api/template/contact-options?form=tel1605" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
TPAYLOAD=$(PKP="$PKP" PCK="$PCK" TCOID="$TCOID" TQIDS="$TQIDS" NCODE2=$("$VPY" -c "
import sys; sys.path.insert(0, '.')
from app.utils.national_code import make_valid_national_code
print(make_valid_national_code('987654321'))") "$VPY" -c '
import json, os
answers = json.loads(os.environ["TQIDS"])
print(json.dumps({
  "form_key": "tel1605", "first_name": "زهرا", "last_name": "آزمون",
  "national_code": os.environ["NCODE2"], "phone": "09121110009",
  "province_id": int(os.environ["PKP"]), "county_id": int(os.environ["PCK"]),
  "survey_date": "1405/09/22",
  "contact_option_id": int(os.environ["TCOID"]), "answers": answers,
}, ensure_ascii=False))')
TRESP=$(curl -s -b "$CO" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$TPAYLOAD")
chk "ثبت فرم تلفنی سالم" "yes" "$(echo "$TRESP" | $VPY -c "import json,sys; print('yes' if json.load(sys.stdin).get('id') else 'no')")"
has "فرم تلفنی هم کد پیگیری دارد" "$TRESP" '"tracking_code":"TR-'
EXL=$(curl -s -b "$CA" -o /tmp/v1200_export.xlsx -w '%{http_code}' "$B/api/surveys/export/excel")
chk "خروجی اکسل با ستون کد پیگیری" "200" "$EXL"
XLSX_XML=$(unzip -p /tmp/v1200_export.xlsx xl/worksheets/sheet1.xml)
has "ستون کد پیگیری در اکسل" "$XLSX_XML" "کد پیگیری"
has "ستون کارگاه در اکسل (عنوان کارگاه)" "$XLSX_XML" "عنوان کارگاه"

echo "== 10) idempotent — ری‌استارت سرور =="
stop
boot
H=$(curl -s http://127.0.0.1:$PORT/healthz)
chk "بعد از ری‌استارت healthz سالم است" "ok" "$(echo "$H" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["status"])')"
CODES=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from sqlalchemy import select, func
from app.database import SessionLocal
from app.models import Survey
with SessionLocal() as db:
    total = db.scalar(select(func.count()).select_from(Survey))
    withcode = db.query(Survey).filter(Survey.tracking_code != '').count()
    print(f"{total}|{withcode}")
EOF
)
chk "بعد از ری‌استارت همهٔ رکوردها کد دارند و کد تکراری/جدید ساخته نمی‌شود" "yes" "$(echo "$CODES" | awk -F'|' '{print ($1 == $2) ? "yes" : "no"}')"

stop
echo ""
echo "RESULT: $PASS PASS / $FAIL FAIL"
[ "$FAIL" = "0" ] && exit 0 || exit 1

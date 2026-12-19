#!/bin/bash
# تست نسخهٔ 1.21.0 — رفع خطای «به این نوع فرم دسترسی ندارید.» هنگام کلیک روی فرم جدید:
#  A) مهاجرت خودکار: فرم تازه (کارگاه) به «فرم‌های مجاز» کاربران محدودشدهٔ قبلی اضافه می‌شود
#  B) صفحهٔ خطای دوستانه HTML به‌جای JSON خام (فرم غیرمجاز، فرم ناشناخته، رکورد)
#  C) بازبینی کامل سامانهٔ فرم: صفحهٔ ثبت همهٔ فرم‌ها، ثبت رکورد، چاپ، آرشیو،
#     استخراج، داشبورد، انتقادات، خروجی اکسل، مدیریت الگو و سطح دسترسی فرم‌ها
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
VPY=/home/z/my-project/venv/bin/python3
PORT=3016
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_v1210.db"
export SURVEY_SELF_URL="http://127.0.0.1:$PORT"
export SURVEY_ADMIN_PASSWORD="admin123"
LOG="$APP_DIR/logs/test-server-v1210.log"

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
rm -f data/test_v1210.db
rm -f "$LOG"
boot
H=$(curl -s http://127.0.0.1:$PORT/healthz)
chk "healthz نسخهٔ 1.21.0" "1.21.0" "$(echo "$H" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["version"])')"
chk "healthz نسخهٔ schema = 5 (جدول app_meta)" "5" "$(echo "$H" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["schema"])')"

echo "== 1) مدیر + کاربر محدودشدهٔ قدیمی (فهرست فرم‌های مجاز بدون فرم جدید) =="
CA=/tmp/v1210_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"
chk "ورود مدیر" "200" "$(code -b "$CA" "$B/users")"
# کاربر محدودشده با فهرست مشخص قدیمی — دقیقاً وضعیت کاربران کارفرما پیش از 1.21
curl -s -b "$CA" -X POST "$B/api/users" -H "Content-Type: application/json" -d '{"username":"oldforms","full_name":"کاربر فهرست قدیمی","password":"Old#2026x","role":"operator","level":"user","must_change_password":false,"allowed_forms":["tel1605","navatel","individual","group","acute"]}' > /dev/null
chk "ساخت کاربر محدودشده" "yes" "$($VPY -c "
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.username=='oldforms')).first()
    print('yes' if u and 'workshop' not in (u.allowed_forms or '') else 'no')")"

echo "== 2) شبیه‌سازی لحظهٔ ارتقا: حذف حافظهٔ app_meta و استارت دوباره =="
# دیتابیس کارفرما ردیف app_meta ندارد (پیش از 1.21)؛ استارت اول نسخهٔ جدید
# باید فرم کارگاه را به همهٔ کاربران محدودشدهٔ موجود اعطا کند
stop
$VPY - <<'EOF' > /dev/null 2>&1
import sys; sys.path.insert(0, '.')
from sqlalchemy import delete
from app.database import SessionLocal
from app.models import AppMeta
with SessionLocal() as db:
    db.execute(delete(AppMeta))
    db.commit()
EOF
rm -f "$LOG"
boot
GOT=$($VPY -c "
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.username=='oldforms')).first()
    print('yes' if 'workshop' in [k.strip() for k in (u.allowed_forms or '').split(',')] else 'no')")
chk "فرم کارگاه به فهرست مجاز کاربر محدودشده اضافه شد" "yes" "$GOT"
chk "حافظهٔ app_meta با کلیدهای رجیستری پر شد" "yes" "$($VPY -c "
import sys; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.models import AppMeta
with SessionLocal() as db:
    row = db.get(AppMeta, 'granted_form_keys')
    ks = set((row.value or '').split(','))
    print('yes' if {'tel1605','navatel','individual','group','acute','workshop','tel'} <= ks else 'no')")"

echo "== 3) کاربر محدودشده حالا فرم کارگاه را می‌بیند و باز می‌کند =="
CU=/tmp/v1210_old.txt; rm -f "$CU"
LOC=$(curl -s -c "$CU" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=oldforms&password=Old#2026x")
chk "ورود کاربر محدودشده" "yes" "$(echo "$LOC" | grep -q '/app/' && echo yes || echo no)"
MENU=$(curl -s -b "$CU" "$B/records")
has "لینک فرم کارگاه در منوی فرم‌ها هست" "$MENU" "/app/form/workshop"
chk "باز شدن صفحهٔ ثبت فرم کارگاه (قبلاً ۴۰۳ JSON)" "200" "$(code -b "$CU" "$B/form/workshop")"

echo "== 4) اجرای دوبارهٔ استارت — مهاجرت تکراری نیست (idempotent) =="
stop
rm -f "$LOG"
boot
DUP=$($VPY -c "
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.username=='oldforms')).first()
    ks = [k.strip() for k in (u.allowed_forms or '').split(',')]
    print('yes' if ks.count('workshop') == 1 else 'no')")
chk "فهرست مجاز کاربر دست‌نخورده ماند (بدون تکرار workshop)" "yes" "$DUP"

echo "== 5) پس‌گرفتن صریح فرم توسط مدیر → صفحهٔ خطای دوستانه، نه JSON خام =="
UID_OLD=$($VPY -c "
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    print(db.scalars(select(User).where(User.username=='oldforms')).first().id)")
curl -s -b "$CA" -X PATCH "$B/api/users/$UID_OLD" -H "Content-Type: application/json" -d '{"allowed_forms":["tel1605","navatel","individual","group","acute"]}' > /dev/null
chk "پس گرفتن فرم کارگاه توسط مدیر" "yes" "$($VPY -c "
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import User
with SessionLocal() as db:
    u = db.scalars(select(User).where(User.username=='oldforms')).first()
    print('yes' if 'workshop' not in (u.allowed_forms or '') else 'no')")"
ERRPAGE=$(curl -s -b "$CU" "$B/form/workshop")
chk "کد وضعیت ۴۰۳ حفظ شده" "403" "$(code -b "$CU" "$B/form/workshop")"
has "پیام دوستانهٔ فارسی نشان داده می‌شود" "$ERRPAGE" "این فرم برای حساب کاربری شما باز نشده است"
has "نام فرم در پیام آمده" "$ERRPAGE" "فرم ارزشیابی کارگاه‌های آموزشی"
has "راهنمای رفع (مراجعه به مدیر) هست" "$ERRPAGE" "فرم‌های مجاز"
nohas "دیگر پیام خام JSON نیست" "$ERRPAGE" '"detail"'
nohas "دیگر پیام قدیمی خام نیست" "$ERRPAGE" "به این نوع فرم دسترسی ندارید"
chk "فرم ناشناخته هم صفحهٔ دوستانه ۴۰۴ می‌دهد" "404" "$(code -b "$CU" "$B/form/nothing")"
has "پیام ۴۰۴ دوستانه" "$(curl -s -b "$CU" "$B/form/nothing")" "چنین فرمی در سامانه ثبت نشده است"

echo "== 6) بازبینی کامل سامانهٔ فرم — صفحهٔ ثبت همهٔ فرم‌ها برای مدیر =="
for F in tel1605 navatel individual group acute workshop; do
  chk "صفحهٔ ثبت فرم $F باز می‌شود" "200" "$(code -b "$CA" "$B/form/$F")"
done

echo "== 7) ثبت رکورد در همهٔ فرم‌ها + کد پیگیری + چاپ =="
PROVID=$(curl -s -b "$CA" "$B/api/provinces" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
CNTID=$(curl -s -b "$CA" "$B/api/counties?province_id=$PROVID" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
NCODE=$($VPY -c "
import sys; sys.path.insert(0, '.')
from app.utils.national_code import make_valid_national_code
print(make_valid_national_code('123456789'))")
# tel1605 — سؤال‌ها و وضعیت تماس از جدول؛ مقیاس جدول نظرسنجی: خیلی زیاد/زیاد/متوسط/کم/خیلی کم
TANS=$($VPY -c "
import sys, json; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.services.form_template import questions_for_form, contacts_for_form
with SessionLocal() as db:
    qs = questions_for_form(db, 'tel1605')
    cs = contacts_for_form(db, 'tel1605')
    print(json.dumps({'answers': [{'question_id': q.id, 'value': 'زیاد'} for q in qs], 'contact_id': cs[0].id, 'requires': cs[0].requires_answers}))")
TCID=$(echo "$TANS" | $VPY -c "import json,sys; print(json.load(sys.stdin)['contact_id'])")
TREQ=$(echo "$TANS" | $VPY -c "import json,sys; print('yes' if json.load(sys.stdin)['requires'] else 'no')")
TPAY=$($VPY -c "
import json, os, sys; sys.path.insert(0, '.')
tans = json.loads('''$TANS''')
print(json.dumps({
  'form_key': 'tel1605', 'first_name': 'آزمون', 'last_name': 'تلفنی',
  'national_code': '$NCODE', 'phone': '09121112233',
  'province_id': int('$PROVID'), 'county_id': int('$CNTID'),
  'survey_date': '1405/09/10', 'contact_option_id': int('$TCID'),
  'answers': tans['answers'],
}, ensure_ascii=False))")
TRESP=$(curl -s -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$TPAY")
TID=$(echo "$TRESP" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('id') or 0)")
chk "ثبت فرم تلفنی ۱۶۰۵" "yes" "$([ "$TID" -gt 0 ] && echo yes || echo no)"
# individual
# individual — مقیاس جدول نظرسنجی
IANS=$($VPY -c "
import sys, json; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.services.form_template import questions_for_form, contacts_for_form
with SessionLocal() as db:
    qs = questions_for_form(db, 'individual')
    cs = contacts_for_form(db, 'individual')
    print(json.dumps({'answers': [{'question_id': q.id, 'value': 'خیلی زیاد'} for q in qs], 'contact_id': cs[0].id}))")
ICID=$(echo "$IANS" | $VPY -c "import json,sys; print(json.load(sys.stdin)['contact_id'])")
IPAY=$($VPY -c "
import json, sys; sys.path.insert(0, '.')
ians = json.loads('''$IANS''')
print(json.dumps({
  'form_key': 'individual', 'first_name': 'آزمون', 'last_name': 'فردی',
  'national_code': '$NCODE', 'phone': '09121112244',
  'province_id': int('$PROVID'), 'county_id': int('$CNTID'),
  'survey_date': '1405/09/11', 'contact_option_id': int('$ICID'),
  'answers': ians['answers'],
}, ensure_ascii=False))")
IRESP=$(curl -s -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$IPAY")
IID=$(echo "$IRESP" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('id') or 0)")
chk "ثبت فرم فردی" "yes" "$([ "$IID" -gt 0 ] && echo yes || echo no)"
# group
GANS=$($VPY -c "
import sys, json; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.services.form_template import questions_for_form, contacts_for_form
with SessionLocal() as db:
    qs = questions_for_form(db, 'group')
    cs = contacts_for_form(db, 'group')
    print(json.dumps({'answers': [{'question_id': q.id, 'value': 'متوسط'} for q in qs], 'contact_id': cs[0].id}))")
GCID=$(echo "$GANS" | $VPY -c "import json,sys; print(json.load(sys.stdin)['contact_id'])")
GPAY=$($VPY -c "
import json, sys; sys.path.insert(0, '.')
gans = json.loads('''$GANS''')
print(json.dumps({
  'form_key': 'group', 'first_name': 'آزمون', 'last_name': 'گروهی',
  'national_code': '$NCODE', 'phone': '09121112255',
  'province_id': int('$PROVID'), 'county_id': int('$CNTID'),
  'survey_date': '1405/09/12', 'contact_option_id': int('$GCID'),
  'answers': gans['answers'],
}, ensure_ascii=False))")
GRESP=$(curl -s -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$GPAY")
GID=$(echo "$GRESP" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('id') or 0)")
chk "ثبت فرم گروهی" "yes" "$([ "$GID" -gt 0 ] && echo yes || echo no)"
# acute — گزینه‌ها از جدول (سطح شدت سه‌سطحی رسمی)؛ فیلدهای متنی اختیاری
APAY=$(printf '{"form_key":"acute","first_name":"آزمون","last_name":"حاد","national_code":"%s","phone":"09121112266","province_id":%s,"county_id":%s,"survey_date":"1405/09/13","acute_data":{"age":"27","address":"تهران، خیابان آزمون","risk_types":["سایر"],"risk_other":"آزمون خطر","referral_types":["سایر"],"referral_other":"آزمون ارجاع","severity":"سطح ۲ (متوسط)","current_danger":"خلاصهٔ ارزیابی اولیهٔ مورد"},"criticism":""}' "$NCODE" "$PROVID" "$CNTID")
ARESP=$(curl -s -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$APAY")
AID=$(echo "$ARESP" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('id') or 0)")
chk "ثبت فرم مورد حاد" "yes" "$([ "$AID" -gt 0 ] && echo yes || echo no)"
# workshop — سؤال‌ها با مقیاس چهارگزینه‌ای
WANS=$($VPY -c "
import sys, json; sys.path.insert(0, '.')
from app.database import SessionLocal
from app.services.form_template import questions_for_form
with SessionLocal() as db:
    qs = questions_for_form(db, 'workshop')
    print(json.dumps([{'question_id': q.id, 'value': 'عالی' if i % 2 == 0 else 'خوب'} for i, q in enumerate(qs)]))")
WPAY=$($VPY -c "
import json, sys; sys.path.insert(0, '.')
wans = json.loads('''$WANS''')
print(json.dumps({
  'form_key': 'workshop', 'province_id': int('$PROVID'), 'county_id': int('$CNTID'),
  'survey_date': '1405/09/20',
  'extra_data': {'workshop_title': 'کارگاه بازبینی کامل', 'professor_name': 'دکتر بازبینی', 'workshop_date': '1405/09/15', 'workshop_location': 'سالن جلسات', 'info_source': ['سایت']},
  'answers': wans,
}, ensure_ascii=False))")
WRESP=$(curl -s -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$WPAY")
WID=$(echo "$WRESP" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('id') or 0)")
chk "ثبت فرم کارگاه" "yes" "$([ "$WID" -gt 0 ] && echo yes || echo no)"
WCODE=$(echo "$WRESP" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('tracking_code') or '')")
chk "کد پیگیری TR- برای کارگاه صادر شد" "yes" "$(echo "$WCODE" | grep -q '^TR-' && echo yes || echo no)"
# چاپ هر پنج رکورد (هر قالب چاپ)
for RID in "$TID" "$IID" "$GID" "$AID" "$WID"; do
  chk "صفحهٔ چاپ رکورد $RID باز می‌شود" "200" "$(code -b "$CA" "$B/print/$RID")"
done

echo "== 8) آرشیو، استخراج، داشبورد، انتقادات، اکسل، الگو، سطح دسترسی =="
chk "صفحهٔ آرشیو فرم‌ها" "200" "$(code -b "$CA" "$B/records")"
NREC=$(curl -s -b "$CA" "$B/api/surveys" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')
chk "هر ۵ رکورد در آرشیو هست" "5" "$NREC"
chk "صفحهٔ استخراج داده" "200" "$(code -b "$CA" "$B/extract")"
EXKEYS=$(curl -s -b "$CA" "$B/api/extract/schema" -o /dev/null -w '%{http_code}')
chk "API اسکیمای استخراج" "200" "$EXKEYS"
chk "صفحهٔ داشبورد" "200" "$(code -b "$CA" "$B/dashboard")"
chk "API داشبورد" "200" "$(code -b "$CA" "$B/api/dashboard")"
chk "صفحهٔ انتقادات و پیشنهادات" "200" "$(code -b "$CA" "$B/criticisms")"
XLSX=$(curl -s -b "$CA" "$B/api/extract/excel" -o /tmp/v1210_export.xlsx -w '%{http_code}')
chk "خروجی اکسل (۲۰۰)" "200" "$XLSX"
chk "امضای فایل اکسل درست است" "yes" "$(head -c 2 /tmp/v1210_export.xlsx | grep -q PK && echo yes || echo no)"
TPL=$(curl -s -b "$CA" "$B/template")
has "فرم کارگاه در مدیریت الگو هست" "$TPL" "workshop"
chk "صفحهٔ سطح دسترسی فرم‌ها" "200" "$(code -b "$CA" "$B/form-access")"
FAWORK=$(curl -s -b "$CA" "$B/api/form-access" | $VPY -c "import json,sys; print('yes' if any(r['form_key']=='workshop' for r in json.load(sys.stdin)['rules']) else 'no')")
chk "قاعدهٔ فرم کارگاه در سطح دسترسی ثبت شده" "yes" "$FAWORK"

echo "== 9) خطای ثبت API همچنان پیام JSON روشن دارد (برای fetch فرم) =="
BAD=$(printf '{"form_key":"workshop","province_id":%s,"county_id":%s,"survey_date":"1405/09/20","extra_data":{},"answers":[]}' "$PROVID" "$CNTID")
chk "ثبت کارگاه بدون داده → ۴۲۲" "422" "$(curl -s -o /dev/null -w '%{http_code}' -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$BAD")"

echo "== 10) وب‌سرویس (api/v1) هم باید فرم کارگاه را درست ثبت کند — یافتهٔ بازبینی =="
KRESP=$(curl -s -b "$CA" -X POST "$B/api/keys" -H "Content-Type: application/json" -d '{"name":"سیستم آزمون ۱٫۲۱","scopes":["create_survey","read_details"]}')
AKEY=$(echo "$KRESP" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('key') or '')")
chk "ساخت کلید وب‌سرویس" "yes" "$([ -n "$AKEY" ] && echo yes || echo no)"
V1WPAY=$($VPY -c "
import json, sys; sys.path.insert(0, '.')
wans = json.loads('''$WANS''')
print(json.dumps({
  'form_key': 'workshop', 'province_id': int('$PROVID'), 'county_id': int('$CNTID'),
  'survey_date': '1405/09/22',
  'extra_data': {'workshop_title': 'کارگاه از وب‌سرویس', 'professor_name': 'دکتر وب‌سرویس', 'workshop_date': '1405/09/18', 'workshop_location': 'سنندج', 'info_source': ['سایت', 'پوستر']},
  'criticism': 'ثبت از سیستم بیرونی',
  'answers': wans,
}, ensure_ascii=False))")
V1W=$(curl -s -X POST "$B/api/v1/surveys" -H "X-API-Key: $AKEY" -H 'Content-Type: application/json' -d "$V1WPAY")
V1WID=$(echo "$V1W" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('id') or 0)")
chk "ثبت فرم کارگاه از وب‌سرویس (قبلاً ۵۰۰)" "yes" "$([ "$V1WID" -gt 0 ] && echo yes || echo no)"
chk "کد پیگیری برای رکورد وب‌سرویس هم صادر شد" "yes" "$(echo "$V1W" | $VPY -c "import json,sys; print('yes' if str(json.load(sys.stdin).get('tracking_code') or '').startswith('TR-') else 'no')")"
V1WREC=$(curl -s -H "X-API-Key: $AKEY" "$B/api/v1/surveys/$V1WID")
chk "فیلد عنوان کارگاه در extra_data ذخیره شد" "کارگاه از وب‌سرویس" "$(echo "$V1WREC" | $VPY -c "import json,sys; print(json.load(sys.stdin)['extra_data']['workshop_title'])")"
chk "انتقادات رکورد وب‌سرویس از دست نمی‌رود" "ثبت از سیستم بیرونی" "$(echo "$V1WREC" | $VPY -c "import json,sys; print(json.load(sys.stdin)['criticism'])")"
# ثبت فرم تلفنی از وب‌سرویس — فیلدهای اختیاری باید ذخیره شوند
V1TPAY=$($VPY -c "
import json, sys; sys.path.insert(0, '.')
tans = json.loads('''$TANS''')
print(json.dumps({
  'form_key': 'tel1605', 'first_name': 'وب‌سرویس', 'last_name': 'تلفنی',
  'national_code': '$NCODE', 'phone': '09121117777',
  'province_id': int('$PROVID'), 'county_id': int('$CNTID'),
  'survey_date': '1405/09/23', 'contact_option_id': int('$TCID'),
  'counselor': 'مشاور وب‌سرویس', 'criticism': 'انتقاد از وب‌سرویس',
  'answers': tans['answers'],
}, ensure_ascii=False))")
V1T=$(curl -s -X POST "$B/api/v1/surveys" -H "X-API-Key: $AKEY" -H 'Content-Type: application/json' -d "$V1TPAY")
V1TID=$(echo "$V1T" | $VPY -c "import json,sys; print(json.load(sys.stdin).get('id') or 0)")
V1TREC=$(curl -s -H "X-API-Key: $AKEY" "$B/api/v1/surveys/$V1TID")
chk "ثبت فرم تلفنی از وب‌سرویس + مشاور + انتقاد ذخیره می‌شود" "yes" "$(echo "$V1TREC" | $VPY -c "import json,sys; d=json.load(sys.stdin); print('yes' if d['counselor']=='مشاور وب‌سرویس' and d['criticism']=='انتقاد از وب‌سرویس' and (d.get('tracking_code') or '').startswith('TR-') else 'no')")"

echo "== 11) فیلدهای کارگاه در استخراج داده (نقص یافتهٔ بازبینی) =="
EXROW=$(curl -s -b "$CA" "$B/api/extract?forms=workshop" )
chk "استخراج کارگاه شامل عنوان کارگاه می‌شود" "yes" "$(echo "$EXROW" | $VPY -c "
import json,sys
d=json.load(sys.stdin)
kinds={c['kind'] for c in d['columns']}
print('yes' if 'workshop_field' in kinds else 'no')")"
chk "مقدار عنوان کارگاه در استخراج درست است" "yes" "$(echo "$EXROW" | $VPY -c "
import json,sys
d=json.load(sys.stdin)
cols=[c for c in d['columns'] if c.get('key')=='workshop_title']
i=d['columns'].index(cols[0])
vals={r[i] for r in d['rows']}
print('yes' if {'کارگاه بازبینی کامل','کارگاه از وب‌سرویس'} <= vals else 'no')")"

echo ""
echo "نتیجهٔ نسخهٔ 1.21.0: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" = "0" ] && echo "همهٔ آزمون‌ها سبز است" || echo "موفقیت‌های ناقص — فهرست FAIL بالا"
stop
exit $([ "$FAIL" = "0" ] && echo 0 || echo 1)

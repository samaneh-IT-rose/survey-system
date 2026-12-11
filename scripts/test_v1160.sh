#!/bin/bash
# تست نسخهٔ 1.16.0 — «الگوی مستقل هر فرم»:
# ویرایش/حذف/افزودن سؤال‌ها و وضعیت‌های تماس در هر فرم فقط همان فرم را تغییر می‌دهد؛
# نواتل دیگر «سهولت دسترسی به سامانه» و «نحوه پاسخگویی» ندارد؛ تغییرها بعد از
# ری‌استارت و اسکریپت آپدیت می‌مانند.
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
VPY=/home/z/my-project/venv/bin/python3
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_v1160.db"
export SURVEY_SELF_URL="http://127.0.0.1:3010"
# از نسخهٔ 1.17.0 رمز مدیر اولیه از متغیر محیطی خوانده می‌شود (سند ممیزی ۳-۲)
export SURVEY_ADMIN_PASSWORD="admin123"
LOG="$APP_DIR/logs/test-server-v1160.log"

PASS=0; FAIL=0
chk() { local name="$1" expect="$2" got="$3"
  if [ "$got" = "$expect" ]; then echo "  PASS $name ($got)"; PASS=$((PASS+1));
  else echo "  FAIL $name — انتظار $expect، دریافت $got"; FAIL=$((FAIL+1)); fi }
has() { local name="$1" hay="$2" needle="$3"
  if echo "$hay" | grep -q "$needle"; then echo "  PASS $name"; PASS=$((PASS+1));
  else echo "  FAIL $name — «$needle» پیدا نشد"; FAIL=$((FAIL+1)); fi }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

boot() {
  $VPY -m uvicorn app.main:app --host 127.0.0.1 --port 3010 --log-level warning >> "$LOG" 2>&1 &
  SRV=$!
  for i in $(seq 1 40); do
    [ "$(code http://127.0.0.1:3010/app/login 2>/dev/null)" = "200" ] && return 0
    sleep 0.5
  done
  echo "FAIL: server did not start"; exit 1
}
stop() { kill $SRV 2>/dev/null; wait $SRV 2>/dev/null; sleep 1; }

echo "== 0) دیتابیس تازه + بوت =="
rm -f data/test_v1160.db
boot
B="http://127.0.0.1:3010/app"
# نسخه باید ≥ 1.16.0 باشد (مجموعه در برابر نسخه‌های بعدی هم اجرا می‌شود)
V16=$(curl -s http://127.0.0.1:3010/healthz | $VPY -c 'import json,sys; v=json.load(sys.stdin)["version"]; a=[int(x) for x in v.split(".")]; print("ok" if a>=[1,16,0] else v)')
chk "healthz نسخهٔ ≥ 1.16.0" "ok" "$V16"

echo "== 1) ورود مدیر =="
CA=/tmp/v1160_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"
chk "ورود مدیر" "200" "$(code -b "$CA" "$B/template")"

qjson() { curl -s -b "$CA" "$B/api/template/questions?form=$1"; }
cjson() { curl -s -b "$CA" "$B/api/template/contact-options?form=$1"; }
qcount() { qjson "$1" | $VPY -c "import json,sys; print(len([q for q in json.load(sys.stdin) if q['is_active']]))"; }
qhas() { qjson "$1" | $VPY -c "
import json,sys
qs=json.load(sys.stdin)
print('yes' if any('$2' in q['text'] for q in qs) else 'no')"; }

echo "== 2) الگوی مستقل هر فرم بعد از نصب تازه =="
chk "۱۶۰۵: ۸ سؤال" "8" "$(qcount tel1605)"
chk "نواتل: ۶ سؤال" "6" "$(qcount navatel)"
chk "نواتل: بدون «سهولت دسترسی به سامانه»" "no" "$(qhas navatel 'سهولت دسترسی به سامانه')"
chk "نواتل: بدون «نحوه پاسخگویی»" "no" "$(qhas navatel 'نحوه پاسخگویی')"
chk "۱۶۰۵: هنوز «سهولت دسترسی به سامانه» دارد" "yes" "$(qhas tel1605 'سهولت دسترسی به سامانه')"
chk "فردی: ۹ سؤال" "9" "$(qcount individual)"
chk "گروهی: ۶ سؤال" "6" "$(qcount group)"

echo "== 3) استقلال ویرایش: ویرایش متن در ۱۶۰۵ نباید نواتل را عوض کند =="
Q1605_ID=$(qjson tel1605 | $VPY -c "import json,sys; qs=[q for q in json.load(sys.stdin) if 'سهولت دسترسی' in q['text']]; print(qs[0]['id'])")
QNAV_ID=$(qjson navatel | $VPY -c "import json,sys; qs=[q for q in json.load(sys.stdin) if 'تمایل به استفاده' in q['text']]; print(qs[0]['id'])")
chk "ids متفاوت (ردیف مستقل)" "yes" "$([ "$Q1605_ID" != "$QNAV_ID" ] && echo yes || echo no)"
chk "PATCH ویرایش در ۱۶۰۵" "200" "$(code -b "$CA" -X PATCH "$B/api/template/questions/$Q1605_ID" -H 'Content-Type: application/json' -d '{"text":"سهولت دسترسی به سامانهٔ ۱۶۰۵ (ویرایش مدیر)"}')"
chk "۱۶۰۵ متن جدید دارد" "yes" "$(qhas tel1605 'ویرایش مدیر')"
chk "نواتل متن قدیمی‌اش سالم است" "yes" "$(qhas navatel 'تمایل به استفاده مجدد')"
NAVSAME=$(qjson navatel | $VPY -c "import json,sys; print(sum(1 for q in json.load(sys.stdin) if 'ویرایش مدیر' in q['text']))")
chk "نواتل تحت تأثیر ویرایش ۱۶۰۵ نیست" "0" "$NAVSAME"

echo "== 4) استقلال حذف: حذف سؤال در نواتل نباید ۱۶۰۵ را عوض کند =="
QNAV_DEL=$(qjson navatel | $VPY -c "import json,sys; qs=[q for q in json.load(sys.stdin) if 'رعایت احترام' in q['text']]; print(qs[0]['id'])")
Q1605_SAME=$(qjson tel1605 | $VPY -c "import json,sys; qs=[q for q in json.load(sys.stdin) if 'رعایت احترام' in q['text']]; print(qs[0]['id'])")
chk "حذف سؤال نواتل (بدون پاسخ)" "200" "$(code -b "$CA" -X DELETE "$B/api/template/questions/$QNAV_DEL")"
chk "نواتل سؤال حذف شد" "5" "$(qcount navatel)"
chk "۱۶۰۵ هنوز سؤال متنظیر را دارد" "yes" "$(qhas tel1605 'رعایت احترام')"
chk "id حذف‌شده در ۱۶۰۵ متفاوت بود" "yes" "$([ "$QNAV_DEL" != "$Q1605_SAME" ] && echo yes || echo no)"

echo "== 5) افزودن سؤال فقط به گروهی =="
chk "POST سؤال گروهی" "200" "$(code -b "$CA" -X POST "$B/api/template/questions" -H 'Content-Type: application/json' -d '{"text":"سؤال جدید فقط گروهی ۱۱۶۰","form":"group"}')"
chk "گروهی ۷ سؤال شد" "7" "$(qcount group)"
chk "فردی سؤال جدید ندارد" "no" "$(qhas individual 'فقط گروهی ۱۱۶۰')"
chk "نواتل سؤال جدید ندارد" "no" "$(qhas navatel 'فقط گروهی ۱۱۶۰')"

echo "== 6) استقلال وضعیت‌های تماس =="
chk "وضعیت تماس ۱۶۰۵: ۴" "4" "$(cjson tel1605 | $VPY -c "import json,sys; print(len(json.load(sys.stdin)))")"
CGRP=$(cjson group | $VPY -c "import json,sys; qs=[c for c in json.load(sys.stdin) if c['text']=='پاسخ داد']; print(qs[0]['id'])")
CTEL=$(cjson tel1605 | $VPY -c "import json,sys; qs=[c for c in json.load(sys.stdin) if c['text']=='پاسخ داد']; print(qs[0]['id'])")
chk "وضعیت تماس گروهی/تلفنی ردیف مستقل" "yes" "$([ "$CGRP" != "$CTEL" ] && echo yes || echo no)"
chk "حذف وضعیت تماس گروهی (بدون رکورد)" "200" "$(code -b "$CA" -X DELETE "$B/api/template/contact-options/$CGRP")"
chk "تلفنی هنوز «پاسخ داد» دارد" "1" "$(cjson tel1605 | $VPY -c "import json,sys; print(sum(1 for c in json.load(sys.stdin) if c['text']=='پاسخ داد'))")"

echo "== 7) ماندگاری بعد از ری‌استارت (سنگ‌قبر + مستقل‌ماندن) =="
stop; boot
chk "بعد از ری‌استارت: نواتل ۵ سؤال (حذف مدیر برگشت)" "5" "$(qcount navatel)"
chk "بعد از ری‌استارت: متن ویرایشی ۱۶۰۵ مانده" "yes" "$(qhas tel1605 'ویرایش مدیر')"
chk "بعد از ری‌استارت: ۱۶۰۵ هنوز ۸ سؤال" "8" "$(qcount tel1605)"
chk "بعد از ری‌استارت: سؤال گروهی مانده" "7" "$(qcount group)"
chk "بعد از ری‌استارت: ردیف‌ها همچنان مستقل" "0" "$($VPY -c "
import os, json, sys
sys.path.insert(0, '$APP_DIR')
os.environ['SURVEY_DATABASE_URL']='sqlite:///$APP_DIR/data/test_v1160.db'
from app.database import SessionLocal
from sqlalchemy import select
from app.models import Question
with SessionLocal() as db:
    rows = db.scalars(select(Question)).all()
    multi = [q for q in rows if len([k for k in (q.form_keys or '').split(',') if k.strip()]) > 1]
    print(len(multi))")"

echo "== 8) اسکریپت همگام‌سازی آپدیت: هیچ تغییری ندهد =="
$VPY scripts/update_template.py >/dev/null 2>&1
chk "اسکریپت آپدیت: نواتل همچنان ۵ سؤال" "5" "$(qcount navatel)"
chk "اسکریپت آپدیت: ۱۶۰۵ همچنان ۸ سؤال" "8" "$(qcount tel1605)"

echo "== 9) رکورد قدیمی تلفنی tel: چاپ سالم + استقلال الگو =="
chk "فرم tel قدیمی ۸ سؤال دارد" "8" "$(qcount tel)"

stop
echo ""
echo "== نتیجه: $PASS PASS, $FAIL FAIL =="
exit $([ "$FAIL" = "0" ] && echo 0 || echo 1)

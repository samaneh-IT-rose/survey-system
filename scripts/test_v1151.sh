#!/bin/bash
# تست نسخهٔ 1.15.1 — کنترل کامل الگو: ویرایش/حذف/غیرفعال‌سازی/ترتیب باید
# بعد از ری‌استارت سرور و اجرای اسکریپت همگام‌سازی آپدیت «ماندار» باشند.
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
VPY=/home/z/my-project/venv/bin/python3
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_v1151.db"
export SURVEY_SELF_URL="http://127.0.0.1:3010"
LOG="$APP_DIR/logs/test-server-v1151.log"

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
rm -f data/test_v1151.db
$VPY scripts/seed.py --demo 30 >/dev/null 2>&1 || true
boot
B="http://127.0.0.1:3010/app"
chk "healthz نسخهٔ جدید" "1.16.0" "$(curl -s http://127.0.0.1:3010/healthz | $VPY -c 'import json,sys; print(json.load(sys.stdin)["version"])')"

echo "== 1) ورود مدیر =="
CA=/tmp/v1151_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"
chk "ورود مدیر" "200" "$(code -b "$CA" "$B/template")"

echo "== 2) dropdown همهٔ فرم‌ها (حتی قدیمی tel) =="
TP=$(curl -s -b "$CA" "$B/template")
has "فرم قدیمی tel در dropdown هست" "$TP" 'value="tel"'
has "برچسب غیرفعال برای tel" "$TP" '(غیرفعال)'
chk "تعداد گزینه‌های dropdown" "6" "$($VPY -c "
import re,sys
h=open('/dev/stdin').read()
print(len(re.findall(r'<option value=\"', h)))" <<< "$TP")"

echo "== 3) ویرایش متن سؤال رسمی (فردی) =="
Q1=$($VPY -c "
import json,urllib.request
req=urllib.request.Request('$B/api/template/questions?form=individual')
print(urllib.request.urlopen(req).read().decode()[:0] or '', end='')
" 2>/dev/null; curl -s -b "$CA" "$B/api/template/questions?form=individual")
Q1ID=$(echo "$Q1" | $VPY -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")
Q1TEXT=$(echo "$Q1" | $VPY -c "import json,sys; print(json.load(sys.stdin)[0]['text'])")
chk "PATCH ویرایش متن" "200" "$(code -b "$CA" -X PATCH "$B/api/template/questions/$Q1ID" -H 'Content-Type: application/json' -d '{"text":"سؤال ویرایش‌شدهٔ مدیر ۱۱۵۱"}')"
chk "متن جدید در لیست هست" "1" "$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | grep -c 'ویرایش‌شدهٔ مدیر')"
chk "متن رسمی قدیمی تکراری نشده" "0" "$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | $VPY -c "
import json,sys
print(sum(1 for q in json.load(sys.stdin) if q['text']=='$Q1TEXT'))")"

echo "== 4) غیرفعال‌سازی سؤال رسمی دوم =="
Q2ID=$(echo "$Q1" | $VPY -c "import json,sys; print(json.load(sys.stdin)[1]['id'])")
chk "PATCH غیرفعال" "200" "$(code -b "$CA" -X PATCH "$B/api/template/questions/$Q2ID" -H 'Content-Type: application/json' -d '{"is_active":false}')"

echo "== 5) جابه‌جایی ترتیب سؤال سوم =="
Q3ID=$(echo "$Q1" | $VPY -c "import json,sys; print(json.load(sys.stdin)[2]['id'])")
chk "move پایین" "200" "$(code -b "$CA" -X POST "$B/api/template/questions/$Q3ID/move" -H 'Content-Type: application/json' -d '{"direction":"down","form":"individual"}')"

echo "== 6) افزودن سؤال سفارشی + حذف آن =="
chk "POST سؤال سفارشی" "200" "$(code -b "$CA" -X POST "$B/api/template/questions" -H 'Content-Type: application/json' -d '{"text":"سؤال سفارشی تست حذف ۱۱۵۱","form":"individual"}')"
CUSTOM_ID=$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | $VPY -c "
import json,sys
qs=json.load(sys.stdin)
print(next(q['id'] for q in qs if 'سفارشی تست حذف' in q['text']))")
chk "DELETE سؤال بدون پاسخ" "200" "$(code -b "$CA" -X DELETE "$B/api/template/questions/$CUSTOM_ID")"
chk "بعد از حذف در لیست نیست" "0" "$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | grep -c 'سفارشی تست حذف')"

echo "== 7) حذف سؤال رسمیِ دارای پاسخ باید رد شود (دادهٔ نمونه روی فرم فردی است) =="
ANS_ID=$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | $VPY -c "
import json,sys
qs=[q for q in json.load(sys.stdin) if q['is_active']]
print(qs[0]['id'])")
chk "DELETE سؤال دارای پاسخ = 422" "422" "$(code -b "$CA" -X DELETE "$B/api/template/questions/$ANS_ID")"

echo "== 8) وضعیت تماس: غیرفعال + تغییر الزام جدول =="
C1=$(curl -s -b "$CA" "$B/api/template/contact-options?form=individual")
C1ID=$(echo "$C1" | $VPY -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")
chk "PATCH غیرفعال وضعیت تماس" "200" "$(code -b "$CA" -X PATCH "$B/api/template/contact-options/$C1ID" -H 'Content-Type: application/json' -d '{"is_active":false,"requires_answers":false}')"

echo "== 9) گزینهٔ حاد: حذف + افزودن سفارشی =="
R1=$(curl -s -b "$CA" "$B/api/template/acute-options?kind=risk")
R1ID=$(echo "$R1" | $VPY -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")
R1TEXT=$(echo "$R1" | $VPY -c "import json,sys; print(json.load(sys.stdin)[0]['text'])")
chk "DELETE گزینهٔ حاد" "200" "$(code -b "$CA" -X DELETE "$B/api/template/acute-options/$R1ID")"
chk "POST گزینهٔ سفارشی حاد" "200" "$(code -b "$CA" -X POST "$B/api/template/acute-options" -H 'Content-Type: application/json' -d '{"kind":"risk","text":"گزینهٔ سفارشی خطر ۱۱۵۱"}')"

echo "== 10) ری‌استارت سرور (ensure_form_templates اجرا می‌شود) =="
stop
boot
chk "healthz بعد از ری‌استارت" "1.16.0" "$(curl -s http://127.0.0.1:3010/healthz | $VPY -c 'import json,sys; print(json.load(sys.stdin)["version"])')"
QA=$(curl -s -b "$CA" "$B/api/template/questions?form=individual")
chk "متن ویرایش‌شده بعد از ری‌استارت ماند" "1" "$(echo "$QA" | grep -c 'ویرایش‌شدهٔ مدیر')"
chk "متن رسمی قدیمی دوباره نساخته نشد" "0" "$(echo "$QA" | $VPY -c "
import json,sys
print(sum(1 for q in json.load(sys.stdin) if q['text']=='$Q1TEXT'))")"
chk "سؤال ویرایش‌شده در همان جای اول ماند" "1" "$(echo "$QA" | $VPY -c "
import json,sys
qs=json.load(sys.stdin)
print(1 if qs[0]['id']==$Q1ID else 0)")"
chk "سؤال غیرفعال بعد از ری‌استارت هنوز غیرفعال" "0" "$(echo "$QA" | $VPY -c "
import json,sys
qs=json.load(sys.stdin)
q2=[q for q in qs if q['id']==$Q2ID][0]
print(1 if q2['is_active'] else 0)")"
chk "سؤال سفارشی حذف‌شده برنگشت" "0" "$(echo "$QA" | grep -c 'سفارشی تست حذف')"
chk "وضعیت تماس غیرفعال ماند" "0" "$(curl -s -b "$CA" "$B/api/template/contact-options?form=individual" | $VPY -c "
import json,sys
cs=json.load(sys.stdin)
c=[c for c in cs if c['id']==$C1ID][0]
print(1 if c['is_active'] else 0)")"
chk "الزام جدول تغییر‌یافته ماند" "0" "$(curl -s -b "$CA" "$B/api/template/contact-options?form=individual" | $VPY -c "
import json,sys
cs=json.load(sys.stdin)
c=[c for c in cs if c['id']==$C1ID][0]
print(1 if c['requires_answers'] else 0)")"
chk "گزینهٔ حاد حذف‌شده برنگشت" "0" "$(curl -s -b "$CA" "$B/api/template/acute-options?kind=risk" | grep -c "$R1TEXT")"
chk "گزینهٔ سفارشی حاد ماند" "1" "$(curl -s -b "$CA" "$B/api/template/acute-options?kind=risk" | grep -c 'سفارشی خطر')"

echo "== 11) اسکریپت همگام‌سازی آپدیت (شبیه‌سازی آپدیت بعدی) + ری‌استارت دوباره =="
ORDER_BEFORE=$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | $VPY -c "
import json,sys
print(','.join(str(q['id']) for q in json.load(sys.stdin)))")
stop
SURVEY_DATABASE_URL="$SURVEY_DATABASE_URL" $VPY scripts/update_template.py | tail -1
boot
chk "متن ویرایش‌شده بعد از اسکریپت آپدیت ماند" "1" "$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | grep -c 'ویرایش‌شدهٔ مدیر')"
ORDER_AFTER=$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | $VPY -c "
import json,sys
print(','.join(str(q['id']) for q in json.load(sys.stdin)))")
chk "ترتیب سؤال‌ها بعد از اسکریپت آپدیت دست‌نخورده" "$ORDER_BEFORE" "$ORDER_AFTER"
chk "سؤال رسمیِ ویرایش‌شده تکراری نشده" "0" "$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | $VPY -c "
import json,sys
print(sum(1 for q in json.load(sys.stdin) if q['text']=='$Q1TEXT'))")"

echo "== 12) همگام‌سازی دوباره idempotent است =="
OUT2=$(SURVEY_DATABASE_URL="$SURVEY_DATABASE_URL" $VPY scripts/update_template.py 2>&1 | tail -1)
has "خروجی امن اسکریپت" "$OUT2" "دست‌نخورده"

stop
echo ""
echo "SUMMARY: $PASS pass, $FAIL fail"
[ "$FAIL" = "0" ]

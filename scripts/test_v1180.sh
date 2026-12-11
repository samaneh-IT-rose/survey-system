#!/bin/bash
# تست نسخهٔ 1.18.0 — درخواست کارفرما (بررسی اجمالی بعد از 1.17.0):
#  ۱) ریشهٔ «نمایش رمز = نامشخص»: کاربرِ دارای رمز سفارشیِ قبل از 1.17.0
#     - GET password → null (همان نامشخصِ قبلی — تشخیص درست)
#     - POST password/reset → rose1234 + نمایش فوری + ورود کاربر با rose1234
#  ۲) ترمیم خودکار در ورود موفق: کاربر با رمز سفارشی وارد می‌شود → بدون هیچ
#     تغییری password_enc پر می‌شود و مدیر از آن پس رمز را می‌بیند
#  ۳) endpointهای جدید با گارد نقش: کاربر عادی → 403
#  ۴) بازگردانی فیلتر کاربران (استان، نام یا کد ملی، نقش) در صفحهٔ کاربران
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
VPY=/home/z/my-project/venv/bin/python3
PORT=3013
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_v1180.db"
export SURVEY_SELF_URL="http://127.0.0.1:$PORT"
export SURVEY_ADMIN_PASSWORD="admin123"
LOG="$APP_DIR/logs/test-server-v1180.log"

PASS=0; FAIL=0
chk() { local name="$1" expect="$2" got="$3"
  if [ "$got" = "$expect" ]; then echo "  PASS $name ($got)"; PASS=$((PASS+1));
  else echo "  FAIL $name — انتظار $expect، دریافت $got"; FAIL=$((FAIL+1)); fi }
has() { local name="$1" hay="$2" needle="$3"
  if echo "$hay" | grep -q "$needle"; then echo "  PASS $name"; PASS=$((PASS+1));
  else echo "  FAIL $name — «$needle» پیدا نشد"; FAIL=$((FAIL+1)); fi }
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
rm -f data/test_v1180.db
rm -f "$LOG"
boot
H=$(curl -s http://127.0.0.1:$PORT/healthz)
V18=$(echo "$H" | $VPY -c 'import json,sys; v=json.load(sys.stdin)["version"]; a=[int(x) for x in v.split(".")]; print("ok" if a>=[1,18,0] else v)')
chk "healthz نسخهٔ ≥ 1.18.0" "ok" "$V18"

echo "== 1) ورود مدیر =="
CA=/tmp/v1180_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"
chk "ورود مدیر" "200" "$(code -b "$CA" "$B/users")"

echo "== 2) فیلتر کاربران — عناصر صفحه (بازگردانی دکمهٔ فیلتر) =="
USERS_HTML=$(curl -s -b "$CA" "$B/users")
has "نوار فیلتر کاربران" "$USERS_HTML" 'فیلتر کاربران'
has "فیلتر استان" "$USERS_HTML" 'id="uf_province"'
has "فیلتر نام یا کد ملی" "$USERS_HTML" 'id="uf_search"'
has "فیلتر نقش" "$USERS_HTML" 'id="uf_role"'
has "دکمهٔ اعمال فیلتر" "$USERS_HTML" 'id="btnFilter"'
has "دکمهٔ حذف فیلتر" "$USERS_HTML" 'id="btnClearFilter"'
has "دکمهٔ بازنشانی رمز در مودال نمایش" "$USERS_HTML" 'id="pwModalReset"'
JS_OK=$(node --check app/static/js/users.js 2>&1 && echo yes)
chk "سینتکس users.js" "yes" "$JS_OK"
has "منطق فیلتر در users.js" "$(cat app/static/js/users.js)" 'applyFilters'

echo "== 3) کاربر با رمز سفارشیِ نسخهٔ 1.17 → رمز همان ابتدا قابل نمایش است =="
curl -s -b "$CA" -X POST "$B/api/users" -H "Content-Type: application/json" -d '{"username":"usera","full_name":"کاربر الف","password":"S3cret!Pass","role":"operator","level":"user","must_change_password":false,"province_name":"خراسان رضوی","national_id":"1000000011"}' > /dev/null
A_ID=$(curl -s -b "$CA" "$B/api/users" | $VPY -c 'import json,sys; print([u["id"] for u in json.load(sys.stdin) if u["username"]=="usera"][0])')
PW=$(curl -s -b "$CA" "$B/api/users/$A_ID/password")
chk "نمایش رمز کاربر تازه (بدون نامشخص)" "S3cret!Pass" "$(jqv "$PW" 'd["password"]')"

echo "== 4) شبیه‌سازی کاربر قبل از 1.17 (رمز سفارشی، password_enc خالی) =="
curl -s -b "$CA" -X POST "$B/api/users" -H "Content-Type: application/json" -d '{"username":"userb","full_name":"کاربر ب","password":"OldCustom99","role":"operator","level":"user","must_change_password":false,"province_name":"سیستان و بلوچستان","national_id":"1000000022"}' > /dev/null
B_ID=$(curl -s -b "$CA" "$B/api/users" | $VPY -c 'import json,sys; print([u["id"] for u in json.load(sys.stdin) if u["username"]=="userb"][0])')
# ستون بازیابی‌شدنی صفر می‌شود — دقیقاً حالت کاربرانی که قبل از 1.17.0 رمزشان را عوض کرده بودند
$VPY - <<'PYEOF'
import sqlite3
con = sqlite3.connect("data/test_v1180.db")
con.execute("UPDATE users SET password_enc='' WHERE username='userb'")
con.commit(); con.close()
PYEOF
PW=$(curl -s -b "$CA" "$B/api/users/$B_ID/password")
chk "رمز قبل از ترمیم → نامشخص (null)" "None" "$(jqv "$PW" 'd["password"]')"
RESET=$(curl -s -b "$CA" -X POST "$B/api/users/$B_ID/password/reset" -H "Content-Type: application/json" -d '{}')
chk "بازنشانی‌ونمایش → rose1234" "rose1234" "$(jqv "$RESET" 'd["password"]')"
PW=$(curl -s -b "$CA" "$B/api/users/$B_ID/password")
chk "بعد از بازنشانی، رمز نمایش داده می‌شود" "rose1234" "$(jqv "$PW" 'd["password"]')"
# کاربر با rose1234 وارد می‌شود و در ورود بعدی رمز خودش را می‌سازد
CB=/tmp/v1180_userb.txt; rm -f "$CB"
LOC=$(curl -s -c "$CB" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=userb&password=rose1234")
has "کاربر ب با rose1234 وارد می‌شود" "$LOC" "change-password"
curl -s -b "$CB" -c "$CB" -o /dev/null -X POST "$B/change-password" --data "current_password=rose1234&new_password=MyNew#2026x&new_password2=MyNew#2026x"
PW=$(curl -s -b "$CA" "$B/api/users/$B_ID/password")
chk "رمز جدید کاربر بلافاصله برای مدیر قابل نمایش است" "MyNew#2026x" "$(jqv "$PW" 'd["password"]')"

echo "== 5) ترمیم خودکار در ورود — کاربر با رمز سفارشیِ بی‌بازیابی وارد می‌شود =="
curl -s -b "$CA" -X POST "$B/api/users" -H "Content-Type: application/json" -d '{"username":"userc","full_name":"کاربر پ","password":"HealMe#777","role":"operator","level":"user","must_change_password":false,"province_name":"خراسان جنوبی","national_id":"1000000033"}' > /dev/null
C_ID=$(curl -s -b "$CA" "$B/api/users" | $VPY -c 'import json,sys; print([u["id"] for u in json.load(sys.stdin) if u["username"]=="userc"][0])')
$VPY - <<'PYEOF'
import sqlite3
con = sqlite3.connect("data/test_v1180.db")
con.execute("UPDATE users SET password_enc='' WHERE username='userc'")
con.commit(); con.close()
PYEOF
chk "ورود عادی کاربر ج با رمز سفارشی" "303" "$(code -o /dev/null -X POST "$B/login" --data "username=userc&password=HealMe#777")"
PW=$(curl -s -b "$CA" "$B/api/users/$C_ID/password")
chk "بعد از یک ورود موفق، رمز برای مدیر قابل نمایش است (ترمیم خودکار)" "HealMe#777" "$(jqv "$PW" 'd["password"]')"

echo "== 6) گارد نقش‌ها — کاربر عادی حق نمایش/بازنشانی رمز ندارد =="
CC=/tmp/v1180_userc.txt; rm -f "$CC"
curl -s -c "$CC" -o /dev/null -X POST "$B/login" --data "username=userc&password=HealMe#777"
chk "GET password کاربر عادی → 403" "403" "$(code -b "$CC" "$B/api/users/$A_ID/password")"
chk "POST reset کاربر عادی → 403" "403" "$(code -b "$CC" -X POST "$B/api/users/$A_ID/password/reset" -H "Content-Type: application/json" -d '{}')"

echo "== 7) داده‌های فیلتر در API فهرست کاربران =="
LIST=$(curl -s -b "$CA" "$B/api/users")
chk "فیلد province_name برای فیلتر استان" "خراسان جنوبی" "$(jqv "$LIST" '[u["province_name"] for u in d if u["username"]=="userc"][0]')"
chk "فیلد role برای فیلتر نقش" "operator" "$(jqv "$LIST" '[u["role"] for u in d if u["username"]=="usera"][0]')"
chk "فیلد role_label" "2" "$(jqv "$LIST" 'len(set(u["role_label"] for u in d))')"

echo "== 8) پایداری پس از ری‌استارت (backfill استارت دوباره اجرا می‌شود) =="
stop
boot
PW=$(curl -s -b "$CA" "$B/api/users/$A_ID/password")
chk "رمز کاربر الف بعد از ری‌استارت" "S3cret!Pass" "$(jqv "$PW" 'd["password"]')"
chk "صفحهٔ کاربران بعد از ری‌استارت" "200" "$(code -b "$CA" "$B/users")"

stop
echo ""
echo "نتیجه: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" = "0" ]

#!/bin/bash
# تست نسخهٔ 1.13.0 — مهاجرت یک‌بارهٔ سرور موجود (rose_migrate):
#   ۱) نقش گروهی کاربران بر اساس «سمت»: مسئولین اجرایی/مدیران کلینیک/مشاوران
#   ۲) بازنشانی رمز همهٔ کاربران عادی به rose1234 + تغییر اجباری در اولین ورود
#   ۳) مدیر سامانه دست‌نخورده می‌ماند
#   ۴) ورود با کد ملی + rose1234 → ریدایرکت به تغییر رمز → ورود موفق بعد از تغییر
#   ۵) مسئول اجرایی: همهٔ فرم‌ها را می‌بیند و ثبت می‌کند؛ رکورد استان دیگر ۴۰۳
#   ۶) مشاور: فقط داده‌های خودش (own_data)
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
mkdir -p "$APP_DIR/logs"
VPY=/home/z/my-project/venv/bin/python3
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_rose.db"
LOG="$APP_DIR/logs/test-server.log"

rm -f data/test_rose.db
$VPY scripts/seed.py | tail -1

$VPY -m uvicorn app.main:app --host 127.0.0.1 --port 3010 --log-level warning >> "$LOG" 2>&1 &
SRV=$!
trap 'kill $SRV 2>/dev/null' EXIT

for i in $(seq 1 30); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:3010/app/login || true)
  [ "$code" = "200" ] && break
  sleep 0.5
done

B="http://127.0.0.1:3010/app"
PASS=0; FAIL=0
chk() { local name="$1" expect="$2" got="$3"
  if [ "$got" = "$expect" ]; then echo "  ✅ $name ($got)"; PASS=$((PASS+1));
  else echo "  ❌ $name — انتظار $expect، دریافت $got"; FAIL=$((FAIL+1)); fi }
J() { local f="$1"; local code="$2"; $VPY -c "
import json,sys
d=json.load(open('$f'))
$code"; }

echo "== 0) وضعیت قبل از مهاجرت: کاربران عادی با رمزهای قدیمی =="
CA=/tmp/rose_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && { curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"; }
chk "مدیر وارد شد" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' "$B/api/users")"

# سه کاربر عادی با سمت‌های سازمانی — مثل سرور واقعی که از اکسل seed شده
mk_u() { # $1=NC $2=name $3=position $4=province $5=old_role
  curl -s -b "$CA" -X POST "$B/api/users" -H 'Content-Type: application/json' -d "{
    \"username\":\"$1\",\"full_name\":\"$2\",\"role\":\"$5\",\"level\":\"user\",
    \"password\":\"oldpass$RANDOM\",\"position\":\"$3\",\"province_name\":\"$4\"}" -o /dev/null
}
mk_u "1000000001" "مسئول یک" "مسئولین اجرایی" "تهران" "operator"
mk_u "1000000002" "مدیر کلینیک یک" "مدیران کلینیک" "تهران" "reporter"
mk_u "1000000003" "مشاور یک" "مشاوران" "تهران" "viewer"
# کاربر بدون سمت سازمانی — نقشش نباید عوض شود
mk_u "1000000004" "بدون گروه" "کارمند" "" "viewer"
curl -s -b "$CA" "$B/api/users" -o /tmp/rose_before.json
chk "۴ کاربر عادی ساخته شد" "4" "$(J /tmp/rose_before.json "print(len([u for u in d if u['level']=='user']))")"

echo "== 1) اجرای مهاجرت rose_migrate =="
OUT=$($VPY -m app.rose_migrate --password rose1234 2>&1); echo "$OUT" | tail -2
chk "مهاجرت با موفقیت اجرا شد" "0" "$?"

echo "== 2) نقش گروهی + رمز یکسان + تغییر اجباری =="
curl -s -b "$CA" "$B/api/users" -o /tmp/rose_after.json
chk "مسئول اجرایی: نقش از سمت «مسئولین اجرایی»" "exec_manager" "$(J /tmp/rose_after.json "print([u['role'] for u in d if u['username']=='1000000001'][0])")"
chk "مدیر کلینیک: نقش از سمت «مدیران کلینیک»" "clinic_manager" "$(J /tmp/rose_after.json "print([u['role'] for u in d if u['username']=='1000000002'][0])")"
chk "مشاور: نقش از سمت «مشاوران»" "counselor" "$(J /tmp/rose_after.json "print([u['role'] for u in d if u['username']=='1000000003'][0])")"
chk "کاربر بدون سمت سازمانی: نقش قبلی حفظ شد" "viewer" "$(J /tmp/rose_after.json "print([u['role'] for u in d if u['username']=='1000000004'][0])")"
chk "هر ۴ کاربر عادی تغییر رمز اجباری دارند" "4" "$(J /tmp/rose_after.json "print(len([u for u in d if u['level']=='user' and u['must_change_password']]))")"

# اجرای دوباره — idempotent
$VPY -m app.rose_migrate --password rose1234 > /dev/null 2>&1
curl -s -b "$CA" "$B/api/users" -o /tmp/rose_after2.json
chk "اجرای دوباره: دسترسی‌ها تغییر نکرد (idempotent)" "exec_manager" "$(J /tmp/rose_after2.json "print([u['role'] for u in d if u['username']=='1000000001'][0])")"

echo "== 3) ورود با کد ملی + rose1234 → تغییر اجباری =="
CU=/tmp/rose_exec.txt; rm -f "$CU"
LOC=$(curl -s -c "$CU" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=1000000001&password=rose1234")
chk "ورود مسئول اجرایی با rose1234 → تغییر رمز اجباری" "yes" "$(echo "$LOC" | grep -q "change-password" && echo yes || echo no)"
curl -s -b "$CU" -c "$CU" -o /dev/null -X POST "$B/change-password" --data "current_password=rose1234&new_password=New#Exec1&new_password2=New#Exec1"
chk "بعد از تغییر رمز: دسترسی API باز شد" "200" "$(curl -s -b "$CU" -o /dev/null -w '%{http_code}' "$B/api/surveys")"
# رمز قدیمی دیگر کار نمی‌کند
chk "rose1234 بعد از تغییر پذیرفته نمی‌شود" "401" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "$B/login" --data "username=1000000001&password=rose1234")"

echo "== 4) مسئول اجرایی: همهٔ فرم‌ها + فقط استان خودش =="
PID_T=$(curl -s -b "$CA" "$B/api/provinces" | $VPY -c "import json,sys; print([p['id'] for p in json.load(sys.stdin) if p['name']=='تهران'][0])")
PID_W=$(curl -s -b "$CA" "$B/api/provinces" | $VPY -c "import json,sys; print([p['id'] for p in json.load(sys.stdin) if p['name']=='آذربایجان غربی'][0])")
CNTY_T=$(curl -s -b "$CA" "$B/api/counties?province_id=$PID_T" | $VPY -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")
CNTY_W=$(curl -s -b "$CA" "$B/api/counties?province_id=$PID_W" | $VPY -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")
CT=$(curl -s -b "$CA" "$B/api/template/contact-options?form=tel" | $VPY -c "import json,sys; d=json.load(sys.stdin); c=[x for x in d if not x['requires_answers']]; print(c[0]['id'] if c else d[0]['id'])")
mk_rec() { # $1=form $2=prov $3=cnty $4=NC $5=cookie
  curl -s -b "$5" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "{
    \"form_key\":\"$1\",\"first_name\":\"رکورد\",\"last_name\":\"$1\",\"national_code\":\"$4\",
    \"phone\":\"09120000000\",\"province_id\":$2,\"county_id\":$3,\"survey_date\":\"1404/08/01\",
    \"contact_option_id\":$CT,\"answers\":[]}" -o /dev/null -w '%{http_code}'
}
chk "ثبت فرم تلفنی استان خودش → 200" "200" "$(mk_rec tel "$PID_T" "$CNTY_T" "0012345679" "$CU")"
chk "ثبت فرم فردی استان خودش → 200" "200" "$(curl -s -b "$CU" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "{
  \"form_key\":\"individual\",\"first_name\":\"رکورد\",\"last_name\":\"فردی\",\"national_code\":\"0012345687\",
  \"phone\":\"09120000001\",\"province_id\":$PID_T,\"county_id\":$CNTY_T,\"survey_date\":\"1404/08/01\",
  \"contact_option_id\":$(curl -s -b "$CA" "$B/api/template/contact-options?form=individual" | $VPY -c "import json,sys; d=json.load(sys.stdin); c=[x for x in d if not x['requires_answers']]; print(c[0]['id'] if c else d[0]['id'])"),\"answers\":[]}" -o /dev/null -w '%{http_code}')"
chk "ثبت فرم استان دیگر → 403" "403" "$(mk_rec tel "$PID_W" "$CNTY_W" "0012345695" "$CU")"

# رکورد استان دیگر توسط مدیر ساخته می‌شود؛ مسئول اجرایی نباید ببیندش
curl -s -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "{
  \"form_key\":\"tel\",\"first_name\":\"غربی\",\"last_name\":\"مدیر\",\"national_code\":\"0012345703\",
  \"phone\":\"09120000002\",\"province_id\":$PID_W,\"county_id\":$CNTY_W,\"survey_date\":\"1404/08/01\",
  \"contact_option_id\":$CT,\"answers\":[]}" -o /dev/null
curl -s -b "$CU" "$B/api/surveys" -o /tmp/rose_list.json
chk "آرشیو مسئول اجرایی: فقط رکوردهای تهران" "تهران" "$(J /tmp/rose_list.json "print(set(i['province']['name'] for i in d['items']).pop() if d['items'] else '-')")"

echo "== 5) مشاور: فقط داده‌های خودش =="
CC=/tmp/rose_cons.txt; rm -f "$CC"
curl -s -c "$CC" -o /dev/null -X POST "$B/login" --data "username=1000000003&password=rose1234"
curl -s -b "$CC" -c "$CC" -o /dev/null -X POST "$B/change-password" --data "current_password=rose1234&new_password=New#Cons1&new_password2=New#Cons1"
# مشاور رکورد خودش را ثبت می‌کند
CONS_RESP=$(curl -s -b "$CC" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "{
  \"form_key\":\"tel\",\"first_name\":\"ثبت\",\"last_name\":\"مشاور\",\"national_code\":\"0012345717\",
  \"phone\":\"09120000003\",\"province_id\":$PID_T,\"county_id\":$CNTY_T,\"survey_date\":\"1404/08/01\",
  \"contact_option_id\":$CT,\"answers\":[]}")
echo "  (ثبت مشاور: $(echo "$CONS_RESP" | head -c 100))"
curl -s -b "$CC" "$B/api/surveys" -o /tmp/rose_cons_list.json
chk "مشاور: فقط رکورد ثبت‌شدهٔ خودش را می‌بیند" "1" "$(J /tmp/rose_cons_list.json "print(d['total'])")"

echo ""
echo "نتیجه: $PASS موفق، $FAIL ناموفق"
[ "$FAIL" = "0" ] && echo "ALL PASSED ✅" || echo "FAILED ❌"
exit $FAIL

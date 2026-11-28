#!/bin/bash
# تست جامع نسخهٔ 1.15.0 — هفت درخواست سفارش‌دهنده:
#   ۱) برچسب «مسئول اجرایی» در همهٔ فرم‌ها (صفحهٔ ثبت + چاپ + اکسل)
#   ۲) «نوع خدمت» کشویی ثابت: تلفنی/فردی/گروهی/حاد (داشبورد + آرشیو + فیلتر سرور)
#   ۳) «انتقادات و پیشنهادات» در فرم مورد حاد حضوری (ثبت + چاپ)
#   ۴) نشان چشم صفحهٔ ورود (حضور دکمه + JS مقاوم‌شده)
#   ۵) مدیریت الگو: حذف سؤال/وضعیت/گزینه + شدت و فوریت + متون همهٔ فرم‌ها
#   ۶) حذف کاربر (API + محافظت‌ها)
#   ۷) منوی «فرم‌ها»: نظرسنجی/پیگیری + دو نوع تلفنی (۱۶۰۵/نواتل)
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
mkdir -p "$APP_DIR/logs"
VPY=/home/z/my-project/venv/bin/python3
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_v1150.db"
export SURVEY_SELF_URL="http://127.0.0.1:3010"
LOG="$APP_DIR/logs/test-server.log"

rm -f data/test_v1150.db
$VPY scripts/seed.py | tail -1

$VPY -m uvicorn app.main:app --host 127.0.0.1 --port 3010 --log-level warning >> "$LOG" 2>&1 &
SRV=$!
trap 'kill $SRV 2>/dev/null' EXIT

for i in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:3010/app/login || true)
  [ "$code" = "200" ] && break
  sleep 0.5
done

B="http://127.0.0.1:3010/app"
PASS=0; FAIL=0
chk() { local name="$1" expect="$2" got="$3"
  if [ "$got" = "$expect" ]; then echo "  ✅ $name ($got)"; PASS=$((PASS+1));
  else echo "  ❌ $name — انتظار $expect، دریافت $got"; FAIL=$((FAIL+1)); fi }
has() { local name="$1" hay="$2" needle="$3"
  if echo "$hay" | grep -q "$needle"; then echo "  ✅ $name"; PASS=$((PASS+1));
  else echo "  ❌ $name — «$needle» پیدا نشد"; FAIL=$((FAIL+1)); fi }
hasnt() { local name="$1" hay="$2" needle="$3"
  if echo "$hay" | grep -q "$needle"; then echo "  ❌ $name — «$needle» نباید باشد"; FAIL=$((FAIL+1));
  else echo "  ✅ $name"; PASS=$((PASS+1)); fi }
J() { $VPY -c "
import json
d=json.load(open('$1'))
$2"; }

echo "== 0) بوت و نسخه =="
chk "healthz نسخهٔ 1.15.0" "1.15.0" "$(curl -s http://127.0.0.1:3010/healthz | $VPY -c 'import json,sys; print(json.load(sys.stdin)["version"])')"

echo "== 1) صفحهٔ ورود — نشان چشم و بدون تاریخ =="
LOGIN=$(curl -s "$B/login")
has "دکمهٔ چشم روی صفحهٔ ورود هست" "$LOGIN" 'class="eyebtn"'
has "JS نشان چشم با preventDefault لود می‌شود" "$(curl -s "$B/static/js/password-toggle.js?v=1")" "preventDefault"
hasnt "پایین صفحهٔ ورود تاریخ نیست" "$LOGIN" "lf-foot"

echo "== 2) ورود مدیر =="
CA=/tmp/v1150_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && { curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"; }
chk "مدیر وارد شد" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' "$B/records")"

echo "== 3) منوی «فرم‌ها» با دو بخش + دو نوع تلفنی =="
REC=$(curl -s -b "$CA" "$B/records")
has "دکمهٔ منو «فرم‌ها»" "$REC" "فرم‌ها<span"
has "سرگروه «نظرسنجی»" "$REC" 'navdrop-group">نظرسنجی'
has "سرگروه «پیگیری»" "$REC" 'navdrop-group">پیگیری'
has "فرم تلفنی ۱۶۰۵ در منو" "$REC" "/form/tel1605"
has "فرم تلفنی نواتل در منو" "$REC" "/form/navatel"
has "فرم حاد در منو" "$REC" "/form/acute"
has "فرم فردی در منو" "$REC" "/form/individual"
hasnt "فرم تلفنی قدیمی (tel) در منو نیست" "$REC" "href=\"$B/form/tel\""

echo "== 4) صفحات فرم تلفنی ۱۶۰۵/نواتل + برچسب مسئول اجرایی =="
F1605=$(curl -s -b "$CA" "$B/form/tel1605")
chk "صفحهٔ ثبت تلفنی ۱۶۰۵" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' "$B/form/tel1605")"
chk "صفحهٔ ثبت تلفنی نواتل" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' "$B/form/navatel")"
has "عنوان ۱۶۰۵ در صفحه" "$F1605" "فرم رضایت‌سنجی مراجعین مشاوره تلفنی (۱۶۰۵)"
has "برچسب نام مسئول اجرایی (فرم ۱۶۰۵)" "$F1605" "نام و نام خانوادگی مسئول اجرایی"
has "برچسب امضای مسئول اجرایی (فرم ۱۶۰۵)" "$F1605" "امضای مسئول اجرایی"
hasnt "برچسب قدیمی کارشناس نظارت حذف شده" "$F1605" "کارشناس نظارت حرفه‌ای"
FIN=$(curl -s -b "$CA" "$B/form/individual")
has "برچسب نام مسئول اجرایی (فرم فردی)" "$FIN" "نام و نام خانوادگی مسئول اجرایی"
has "برچسب امضای مسئول اجرایی (فرم فردی)" "$FIN" "امضای مسئول اجرایی"

echo "== 5) فرم حاد — انتقادات و پیشنهادات + برچسب‌ها =="
FAC=$(curl -s -b "$CA" "$B/form/acute")
has "بخش انتقادات و پیشنهادات در فرم حاد" "$FAC" 'id="criticism"'
has "برچسب نام مسئول اجرایی (فرم حاد)" "$FAC" "نام و نام خانوادگی مسئول اجرایی"
has "سؤال اختلالات از acute_labels رندر می‌شود" "$FAC" "اختلالات روانپزشکی"
SEV_DB=$(curl -s -b "$CA" "$B/api/template/acute-options?kind=severity")
chk "شدت و فوریت از جدول (۳ سطح پیش‌فرض)" "3" "$(echo "$SEV_DB" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')"

echo "== 6) ثبت رکورد روی فرم‌ها + فیلتر نوع خدمت =="
PID=$(curl -s -b "$CA" "$B/api/provinces" | $VPY -c 'import json,sys; d=json.load(sys.stdin); print([p["id"] for p in d if p["name"]=="تهران"][0])')
CID=$(curl -s -b "$CA" "$B/api/counties?province_id=$PID" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
TODAY=$($VPY -c "
import sys; sys.path.insert(0,'.')
from app.utils.jalali import today_jalali_str; print(today_jalali_str())")
# ثبت کامل رکورد نظرسنجی: وضعیت تماس + پاسخ همهٔ سؤال‌های فعال
mk_full_rec() { # $1=form_key $2=name $3=service_type
  local COPT ANS
  COPT=$(curl -s -b "$CA" "$B/api/template/contact-options?form=$1" | $VPY -c 'import json,sys; d=json.load(sys.stdin); req=[c for c in d if c.get("requires_answers")]; print(req[0]["id"] if req else (d[0]["id"] if d else ""))')
  ANS=$(curl -s -b "$CA" "$B/api/template/questions?form=$1" | $VPY -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps([{"question_id":q["id"],"value":"زیاد"} for q in d if q["is_active"]]))')
  curl -s -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "{
    \"form_key\":\"$1\",\"first_name\":\"$2\",\"last_name\":\"تستی\",
    \"national_code\":\"0123456789\",\"phone\":\"09121234567\",
    \"province_id\":$PID,\"county_id\":$CID,\"survey_date\":\"$TODAY\",
    \"contact_option_id\":$COPT,\"service_type\":\"$3\",\"answers\":$ANS}"
}
mk_rec() { # $1=form_key $2=name $3=extra-json (برای فرم حاد)
  curl -s -b "$CA" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "{
    \"form_key\":\"$1\",\"first_name\":\"$2\",\"last_name\":\"تستی\",
    \"national_code\":\"0123456789\",\"phone\":\"09121234567\",
    \"province_id\":$PID,\"county_id\":$CID,\"survey_date\":\"$TODAY\"$3}"
}
R1=$(mk_full_rec "tel1605" "تلفنی۱۶۰۵" "تلفنی")
chk "ثبت رکورد تلفنی ۱۶۰۵" "ok" "$(echo "$R1" | $VPY -c 'import json,sys; d=json.load(sys.stdin); print("ok" if d.get("id") else d)')"
R2=$(mk_full_rec "navatel" "نواتل" "تلفنی")
chk "ثبت رکورد نواتل" "ok" "$(echo "$R2" | $VPY -c 'import json,sys; d=json.load(sys.stdin); print("ok" if d.get("id") else d)')"
R3=$(mk_full_rec "individual" "فردی" "مشاورهٔ فردی")
chk "ثبت رکورد فردی" "ok" "$(echo "$R3" | $VPY -c 'import json,sys; d=json.load(sys.stdin); print("ok" if d.get("id") else d)')"
R4=$(mk_rec "acute" "حاد" ',"acute_data":{"age":"30","severity":"سطح ۲ (متوسط)","risk_types":["خشونت"],"referral_types":["روانشناس"],"current_danger":"متن نمونه"},"criticism":"انتقاد نمونه از فرم حاد","answers":[]')
chk "ثبت رکورد حاد با انتقادات" "ok" "$(echo "$R4" | $VPY -c 'import json,sys; d=json.load(sys.stdin); print("ok" if d.get("id") else d)')"
ACUTE_ID=$(echo "$R4" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["id"])')
IND_ID=$(echo "$R3" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["id"])')

fcnt() { curl -s -b "$CA" --get "$B/api/surveys" --data-urlencode "service_type=$1" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["total"])'; }
chk "فیلتر نوع خدمت «تلفنی» → رکوردهای تلفنی (۲)" "2" "$(fcnt "تلفنی")"
chk "فیلتر نوع خدمت «فردی» → رکورد فردی" "1" "$(fcnt "فردی")"
chk "فیلتر نوع خدمت «گروهی» → صفر" "0" "$(fcnt "گروهی")"
chk "فیلتر نوع خدمت «حاد» → رکورد حاد" "1" "$(fcnt "حاد")"

echo "== 7) چاپ رکورد حاد — انتقادات + مسئول اجرایی + شدت از جدول =="
PRINT_AC=$(curl -s -b "$CA" "$B/print/$ACUTE_ID")
chk "چاپ رکورد حاد" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' "$B/print/$ACUTE_ID")"
has "انتقادات روی برگهٔ چاپ حاد" "$PRINT_AC" "انتقاد نمونه از فرم حاد"
has "بخش انتقادات روی چاپ حاد" "$PRINT_AC" "انتقادات و پیشنهادات"
has "امضای مسئول اجرایی روی چاپ حاد" "$PRINT_AC" "امضای مسئول اجرایی"
hasnt "برچسب قدیمی کارشناس روی چاپ حاد" "$PRINT_AC" "کارشناس نظارت حرفه‌ای"
PRINT_IN=$(curl -s -b "$CA" "$B/print/$IND_ID")
has "امضای مسئول اجرایی روی چاپ فردی" "$PRINT_IN" "امضای مسئول اجرایی"

echo "== 8) مدیریت الگو — حذف سؤال/وضعیت/گزینه =="
NQ=$(curl -s -b "$CA" -X POST "$B/api/template/questions" -H 'Content-Type: application/json' -d '{"text":"سؤال آزمایشی حذف","form":"navatel"}')
NQID=$(echo "$NQ" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["id"])')
chk "سؤال جدید فقط برای نواتل ساخته شد" "navatel" "$(echo "$NQ" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["form_keys"])')"
chk "حذف سؤال بدون پاسخ" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X DELETE "$B/api/template/questions/$NQID")"
chk "سؤال حذف‌شده در فهرست نیست" "0" "$(curl -s -b "$CA" "$B/api/template/questions?form=navatel" | $VPY -c "import json,sys; d=json.load(sys.stdin); print(len([q for q in d if q['text']=='سؤال آزمایشی حذف']))")"
QUSED=$(curl -s -b "$CA" "$B/api/template/questions?form=tel1605" | $VPY -c 'import json,sys; d=json.load(sys.stdin); print(d[0]["id"])')
chk "حذف سؤال دارای پاسخ → ۴۲۲" "422" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X DELETE "$B/api/template/questions/$QUSED")"

NC=$(curl -s -b "$CA" -X POST "$B/api/template/contact-options" -H 'Content-Type: application/json' -d '{"text":"وضعیت آزمایشی","requires_answers":false,"form":"tel1605"}')
NCID=$(echo "$NC" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["id"])')
chk "حذف وضعیت تماس بدون رکورد" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X DELETE "$B/api/template/contact-options/$NCID")"

NA=$(curl -s -b "$CA" -X POST "$B/api/template/acute-options" -H 'Content-Type: application/json' -d '{"kind":"severity","text":"سطح آزمایشی"}')
NAID=$(echo "$NA" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["id"])')
chk "حذف گزینهٔ فرم حاد" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X DELETE "$B/api/template/acute-options/$NAID")"

echo "== 9) مدیریت الگو — متون همهٔ فرم‌ها =="
TXTS=$(curl -s -b "$CA" "$B/api/template/form-texts?form=individual")
has "برچسب نام مسئول اجرایی در متون" "$TXTS" "نام و نام خانوادگی مسئول اجرایی"
chk "تغییر برچسب شماره تماس فرم فردی" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X PATCH "$B/api/template/form-texts" -H 'Content-Type: application/json' -d '{"form":"individual","values":{"phone_label":"تلفن ثابت مراجع"}}')"
has "برچسب تغییرشده روی صفحهٔ ثبت" "$(curl -s -b "$CA" "$B/form/individual")" "تلفن ثابت مراجع"
# برگشت به پیش‌فرض
curl -s -b "$CA" -X PATCH "$B/api/template/form-texts" -H 'Content-Type: application/json' -d '{"form":"individual","values":{"phone_label":""}}' -o /dev/null
has "برچسب به پیش‌فرض برگشت" "$(curl -s -b "$CA" "$B/form/individual")" "شماره تماس مراجع"
chk "تغییر متون فرم حاد" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X PATCH "$B/api/template/form-texts" -H 'Content-Type: application/json' -d '{"form":"acute","values":{"psych_disorders":"اختلال روانی"}}')"
has "برچسب تغییرشده روی چاپ حاد" "$(curl -s -b "$CA" "$B/print/$ACUTE_ID")" "۱. اختلال روانی:"

echo "== 10) شدت و فوریت قابل ویرایش =="
chk "افزودن سطح جدید شدت و فوریت" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X POST "$B/api/template/acute-options" -H 'Content-Type: application/json' -d '{"kind":"severity","text":"سطح ویژه"}')"
has "سطح جدید روی صفحهٔ ثبت فرم حاد" "$(curl -s -b "$CA" "$B/form/acute")" "سطح ویژه"
R5=$(mk_rec "acute" "حاد۲" ',"acute_data":{"severity":"سطح ویژه"},"answers":[]')
chk "ثبت رکورد حاد با سطح جدید" "ok" "$(echo "$R5" | $VPY -c 'import json,sys; d=json.load(sys.stdin); print("ok" if d.get("id") else d)')"

echo "== 11) حذف کاربر =="
curl -s -b "$CA" -X POST "$B/api/users" -H 'Content-Type: application/json' -d '{"username":"deluser1","full_name":"کاربر حذف","role":"viewer","level":"user","password":"pass123456"}' -o /tmp/v1150_u.json
DUID=$(J /tmp/v1150_u.json "print(d['record']['id'])")
chk "حذف کاربر عادی" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X DELETE "$B/api/users/$DUID")"
chk "کاربر حذف‌شده در فهرست نیست" "0" "$(curl -s -b "$CA" "$B/api/users" | $VPY -c "import json,sys; d=json.load(sys.stdin); print(len([u for u in d if u['username']=='deluser1']))")"
chk "حذف کاربر ناموجود → ۴۰۴" "404" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X DELETE "$B/api/users/99999")"
ADM_ID=$(curl -s -b "$CA" "$B/api/users" | $VPY -c "import json,sys; d=json.load(sys.stdin); print([u['id'] for u in d if u['is_admin_level']][0])")
chk "حذف خودِ مدیر → ۴۲۲" "422" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' -X DELETE "$B/api/users/$ADM_ID")"

echo "== 12) رگرسیون — RBAC گروه‌های استانی و سؤال‌های مشترک تلفنی =="
curl -s -b "$CA" -X POST "$B/api/users" -H 'Content-Type: application/json' -d '{"username":"1000000001","full_name":"مسئول یک","role":"exec_manager","level":"user","password":"rose12345","province_name":"تهران"}' -o /dev/null
CE=/tmp/v1150_exec.txt; rm -f "$CE"
LOC=$(curl -s -c "$CE" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=1000000001&password=rose12345")
echo "$LOC" | grep -q "change-password" && { curl -s -b "$CE" -c "$CE" -o /dev/null -X POST "$B/change-password" --data "current_password=rose12345&new_password=Rose#2026x&new_password2=Rose#2026x"; }
chk "مسئول اجرایی داشبورد ندارد (ریدایرکت)" "303" "$(curl -s -b "$CE" -o /dev/null -w '%{http_code}' "$B/dashboard")"
chk "مسئول اجرایی API داشبورد → ۴۰۳" "403" "$(curl -s -b "$CE" -o /dev/null -w '%{http_code}' "$B/api/dashboard")"
chk "مسئول اجرایی صفحهٔ ثبت ۱۶۰۵ را دارد" "200" "$(curl -s -b "$CE" -o /dev/null -w '%{http_code}' "$B/form/tel1605")"
QS_TEL=$(curl -s -b "$CA" "$B/api/template/questions?form=tel1605" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')
QS_NAV=$(curl -s -b "$CA" "$B/api/template/questions?form=navatel" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')
chk "سؤال‌های مشترک ۱۶۰۵ و نواتل" "yes" "$([ "$QS_TEL" = "$QS_NAV" ] && echo yes || echo no)"
chk "فرم فردی سؤال‌های جدا دارد" "yes" "$([ "$QS_TEL" != "$(curl -s -b "$CA" "$B/api/template/questions?form=individual" | $VPY -c 'import json,sys; print(len(json.load(sys.stdin)))')" ] && echo yes || echo no)"

echo "== 13) خروجی اکسل و PDF =="
chk "اکسل همهٔ رکوردها" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' "$B/api/surveys/export/excel")"
chk "PDF رکورد حاد" "200" "$(curl -s -b "$CA" -o /dev/null -w '%{http_code}' "$B/api/surveys/$ACUTE_ID/pdf")"

echo ""
echo "═══════ نتیجه: $PASS پاس، $FAIL خطا ═══════"
[ "$FAIL" = "0" ]

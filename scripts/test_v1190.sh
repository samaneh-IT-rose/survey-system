#!/bin/bash
# تست نسخهٔ 1.19.1 — بندهای باقی‌ماندهٔ سند ممیزی فنی:
#  ۱) بند ۳-۶: جدول schema_version — ثبت idempotent نسخهٔ schema + گزارش در healthz
#  ۲) APP-04: تزریق فرمول اکسل — مقدار شروع‌شونده با «=» به‌صورت متن امن ذخیره شود
#     (بدون تگ <f> فرمول در XML اکسل) و رکورد عادی دست‌نخورده بماند
#  ۳) بخش secrets: data/secret.key با مجوز 0600 ساخته شود
#  ۴) OPS-01: بستهٔ پشتیبان‌گیری/بازیابی (backup-windows.ps1 + BACKUP-README) + نمونهٔ .env
#  ۵) گارد نقش روی خروجی اکسل (کاربر عادی → ۴۰۳) — رگرسیون
set -u
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
VPY=/home/z/my-project/venv/bin/python3
PORT=3014
export SURVEY_DATABASE_URL="sqlite:////$APP_DIR/data/test_v1190.db"
export SURVEY_SELF_URL="http://127.0.0.1:$PORT"
export SURVEY_ADMIN_PASSWORD="admin123"
LOG="$APP_DIR/logs/test-server-v1190.log"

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
rm -f data/test_v1190.db
rm -f "$LOG"
boot
H=$(curl -s http://127.0.0.1:$PORT/healthz)
VER=$(echo "$H" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["version"])')
chk "healthz نسخه ≥ 1.19.1 گزارش می‌دهد" "yes" "$(echo "$VER" | grep -qE '^1\.(19|2[0-9]+)' && echo yes || echo no)"
chk "healthz نسخهٔ schema را گزارش می‌کند (≥3)" "yes" "$(SCHEMA_VAL=$(echo "$H" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["schema"])'); $VPY -c "print(\"yes\" if int(\"$SCHEMA_VAL\") >= 3 else \"no\")")"

echo "== 1) جدول schema_version — یک ردیف با توضیح =="
SCHEMA_ROW=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import SchemaVersion
with SessionLocal() as db:
    rows = db.scalars(select(SchemaVersion)).all()
    print(f"{len(rows)}|{rows[-1].version if rows else 0}|{'yes' if rows and rows[-1].note else 'no'}")
EOF
)
chk "فقط یک ردیف نسخه ثبت شده" "1|≥3|yes" "$(echo "$SCHEMA_ROW" | awk -F'|' '{print ($2 >= 3) ? $1"|≥3|"($3=="yes"?"yes":"no") : $0}')"

echo "== 2) ورود مدیر =="
CA=/tmp/v1190_admin.txt; rm -f "$CA"
LOC=$(curl -s -c "$CA" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=admin&password=admin123")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CA" -c "$CA" -o /dev/null -X POST "$B/change-password" --data "current_password=admin123&new_password=Adm1n#2026&new_password2=Adm1n#2026"
chk "صفحهٔ کاربران برای مدیر باز است" "200" "$(code -b "$CA" "$B/users")"

echo "== 3) APP-04 — تزریق فرمول اکسل =="
NCODE=$("$VPY" -c "
import sys; sys.path.insert(0, '.')
from app.utils.national_code import make_valid_national_code
print(make_valid_national_code('123456789'))")
NCODE2=$("$VPY" -c "
import sys; sys.path.insert(0, '.')
from app.utils.national_code import make_valid_national_code
print(make_valid_national_code('987654321'))")
curl -s -b "$CA" -X POST "$B/api/users" -H "Content-Type: application/json" -d '{"username":"usera","full_name":"کاربر الف","password":"S3cret!Pass","role":"operator","level":"user","must_change_password":false,"province_name":"خراسان رضوی","national_id":"1000000041"}' > /dev/null
CU=/tmp/v1190_usera.txt; rm -f "$CU"
LOC=$(curl -s -c "$CU" -o /dev/null -w "%{redirect_url}" -X POST "$B/login" --data "username=usera&password=S3cret!Pass")
echo "$LOC" | grep -q "change-password" && curl -s -b "$CU" -c "$CU" -o /dev/null -X POST "$B/change-password" --data "current_password=S3cret!Pass&new_password=Usera#2026&new_password2=Usera#2026"
PROVS=$(curl -s -b "$CU" "$B/api/provinces")
KPID=$(echo "$PROVS" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
CID=$(curl -s -b "$CU" "$B/api/counties?province_id=$KPID" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
QIDS=$(curl -s -b "$CA" "$B/api/template/questions?form=tel1605" | $VPY -c "
import json,sys
qs=[q['id'] for q in json.load(sys.stdin) if q['is_active']]
print(json.dumps([{'question_id': i, 'value': 'زیاد'} for i in qs]))")
COID=$(curl -s -b "$CA" "$B/api/template/contact-options?form=tel1605" | $VPY -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
PAYLOAD=$(KPID="$KPID" CID="$CID" COID="$COID" QIDS="$QIDS" NCODE="$NCODE" "$VPY" -c '
import json, os
answers = json.loads(os.environ["QIDS"])
eq = chr(61); plus = chr(43); q = chr(39)
print(json.dumps({
  "form_key": "tel1605",
  "first_name": eq + "HYPERLINK(\"http://evil.example\",\"کلیک\")",
  "last_name": plus + "cmd|" + q + "/C calc" + q + "!A0",
  "national_code": os.environ["NCODE"], "phone": "09121110000",
  "province_id": int(os.environ["KPID"]), "county_id": int(os.environ["CID"]),
  "survey_date": "1405/08/10",
  "contact_option_id": int(os.environ["COID"]), "answers": answers,
}, ensure_ascii=False))')
CRESP=$(curl -s -b "$CU" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$PAYLOAD")
RID=$(echo "$CRESP" | $VPY -c "import json,sys; d=json.load(sys.stdin); print(d.get('id') or 0)")
chk "ثبت رکورد با نامِ شروع‌شونده با «=» پذیرفته شد" "yes" "$([ "$RID" -gt 0 ] && echo yes || echo no)"
curl -s -b "$CA" -o /tmp/v1190_export.xlsx "$B/api/surveys/export/excel"
chk "خروجی اکسل دانلود شد" "200" "$(code -b "$CA" "$B/api/surveys/export/excel")"
XLSX_XML=$(unzip -p /tmp/v1190_export.xlsx xl/worksheets/sheet1.xml)
nohas "هیچ فرمول جاسازی‌شده در اکسل نیست (بدون تگ <f>)" "$XLSX_XML" "<f>"
has "مقدار خطرناک به‌صورت متن امن ذخیره شده (پیشوند ')" "$XLSX_XML" "'=HYPERLINK"
has "مقدار شروع‌شونده با «+» هم امن شد" "$XLSX_XML" "'+cmd"

echo "== 4) رگرسیون: رکورد عادی و گارد نقش دست‌نخورده =="
PAYLOAD2=$(KPID="$KPID" CID="$CID" COID="$COID" QIDS="$QIDS" NCODE2="$NCODE2" "$VPY" -c '
import json, os
answers = json.loads(os.environ["QIDS"])
print(json.dumps({
  "form_key": "tel1605", "first_name": "زهرا", "last_name": "معلوماتی",
  "national_code": os.environ["NCODE2"], "phone": "09121110001",
  "province_id": int(os.environ["KPID"]), "county_id": int(os.environ["CID"]),
  "survey_date": "1405/08/11",
  "contact_option_id": int(os.environ["COID"]), "answers": answers,
}, ensure_ascii=False))')
CRESP2=$(curl -s -b "$CU" -X POST "$B/api/surveys" -H 'Content-Type: application/json' -d "$PAYLOAD2")
chk "ثبت رکورد عادی سالم" "yes" "$(echo "$CRESP2" | $VPY -c "import json,sys; print('yes' if json.load(sys.stdin).get('id') else 'no')")"
# APP-01 — کاربر بدون مجوز «خروجی اکسل» → 403 (سند ممیزی ماتریس آزمون)
UA_ID=$(curl -s -b "$CA" "$B/api/users" | $VPY -c 'import json,sys; print([u["id"] for u in json.load(sys.stdin) if u["username"]=="usera"][0])')
curl -s -b "$CA" -o /dev/null -X PATCH "$B/api/users/$UA_ID" -H 'Content-Type: application/json' -d '{"permissions":["view"]}'
chk "کاربر بدون مجوز اکسل: خروجی ۴۰۳ (APP-01)" "403" "$(code -b "$CU" "$B/api/surveys/export/excel")"

echo "== 5) بخش secrets — مجوز فایل کلید =="
PERM=$($VPY - <<'EOF'
import os, sys; sys.path.insert(0, '.')
p = 'data/secret.key'
if os.path.exists(p): os.remove(p)
from app.utils.security import get_secret_key
get_secret_key()
print(oct(os.stat(p).st_mode & 0o777))
EOF
)
chk "data/secret.key با مجوز 0600 ساخته می‌شود" "0o600" "$PERM"

echo "== 6) OPS-01 — بستهٔ پشتیبان‌گیری و نمونهٔ .env =="
has "اسکریپت پشتیبان‌گیری pg_dump دارد" "$(cat deploy/backup-windows.ps1)" "pg_dump"
has "اسکریپت پشتیبان‌گیری فایل‌های data\\ را هم می‌گیرد (secret.key)" "$(cat deploy/backup-windows.ps1)" "secret.key"
has "راهنمای بازیابی pg_restore دارد" "$(cat deploy/BACKUP-README.md)" "pg_restore"
has "راهنما هشدار محرمانگی secret.key دارد" "$(cat deploy/BACKUP-README.md)" "محرمانه"
has "نمونهٔ .env — SURVEY_ADMIN_PASSWORD مستند" "$(cat deploy/.env.example)" "SURVEY_ADMIN_PASSWORD"
has "نمونهٔ .env — SURVEY_ALLOW_SIGNUP مستند" "$(cat deploy/.env.example)" "SURVEY_ALLOW_SIGNUP"
has "نمونهٔ .env — SURVEY_DATABASE_URL مستند" "$(cat deploy/.env.example)" "SURVEY_DATABASE_URL"

echo "== 7) idempotent — ری‌استارت سرور ردیف تکراری نمی‌سازد =="
stop
boot
H=$(curl -s http://127.0.0.1:$PORT/healthz)
chk "بعد از ری‌استارت healthz سالم است" "ok" "$(echo "$H" | $VPY -c 'import json,sys; print(json.load(sys.stdin)["status"])')"
chk "بعد از ری‌استارت نسخهٔ schema ≥3 است" "yes" "$(echo "$H" | $VPY -c 'import json,sys; print("yes" if json.load(sys.stdin)["schema"] >= 3 else "no")')"
SCHEMA_ROW=$($VPY - <<'EOF'
import sys; sys.path.insert(0, '.')
from sqlalchemy import select
from app.database import SessionLocal
from app.models import SchemaVersion
with SessionLocal() as db:
    rows = db.scalars(select(SchemaVersion)).all()
    print(len(rows))
EOF
)
chk "بعد از ری‌استارت هنوز فقط یک ردیف نسخه هست (idempotent)" "1" "$SCHEMA_ROW"

stop
echo ""
echo "RESULT: $PASS PASS / $FAIL FAIL"
[ "$FAIL" = "0" ] && exit 0 || exit 1

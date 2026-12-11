# پشتیبان‌گیری و بازیابی — سامانه نظرسنجی (ویندوز)

طبق سند ممیزی فنی (OPS-01): پشتیبان آزموده‌شده و روش بازیابی روشن.

## پشتیبان‌گیری

```
powershell -ExecutionPolicy Bypass -File C:\survey-system\deploy\backup-windows.ps1
```

- دیتابیس PostgreSQL با `pg_dump -Fc` یکپارچه ذخیره می‌شود (نصب SQLite خودش `data\survey.db` را کپی می‌کند).
- فایل‌های حیاتی `data\` (کلید رمزنگاری `secret.key` و ...) هم در همان zip است — **بدون این کلید، رمزهای نمایش‌دادنی و سشن‌ها قابل بازیابی نیستند**.
- خروجی: `C:\survey-system\backups\survey-backup-<تاریخ-ساعت>.zip` — آخرین ۱۴ نگه داشته می‌شود.
- زمان‌بندی خودکار هر شب ساعت ۲: دستور داخل سربرگ خود اسکریپت (schtasks) یک‌بار اجرا شود.

## بازیابی (روی همان سرور یا سرور جدید)

1. برنامه را نصب کنید (`install-windows.ps1`) و سرویس را یک‌بار اجرا و متوقف کنید:
   `cmd /c 'schtasks /End /TN "SurveySystem"'`
2. پشتیبان را در یک پوشهٔ موقت باز کنید.
3. **فایل‌های data\:** محتوای `data\` موجود را با `data\` داخل پشتیبان جایگزین کنید (خصوصاً `secret.key`).
4. **دیتابیس PostgreSQL:**
   ```
   "C:\Program Files\PostgreSQL\16\bin\pg_restore.exe" -U survey -h 127.0.0.1 -p 5432 -d surveydb --clean --if-exists C:\temp\backup\surveydb.dump
   ```
   (رمز `survey` — همان پیش‌فرض سامانه؛ برای SQLite فقط کپی `survey.db` به `data\survey.db`)
5. سرویس را روشن کنید: `cmd /c 'schtasks /Run /TN "SurveySystem"'`
6. کنترل: `http://127.0.0.1:8090/app/healthz` باید `status: ok` و نسخهٔ برنامه و `schema` را نشان دهد؛ ورود مدیر و چند رکورد آرشیو را بازبینی کنید.

## نکتهٔ مهم

- فایل پشتیبان شامل `secret.key` است — محرمانه نگه دارید و فقط روی دیسک/رسانهٔ امن.
- پس از بازیابی روی سرور دیگر، همهٔ کاربران باید دوباره وارد شوند (سشن‌ها با کلید قبلی امضا شده‌اند) — طبیعی و بی‌ضرر است.

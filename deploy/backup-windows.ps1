# ==============================================================
#  Survey System - BACKUP SCRIPT for WINDOWS Server (v1)
#  پشتیبان‌گیری کامل: دیتابیس PostgreSQL + فایل‌های حیاتی data\
#  طبق سند ممیزی فنی (OPS-01) — بدون دست‌زدن به برنامه یا سرویس
#
#  اجرا (دستی یا زمان‌بندی‌شده):
#    powershell -ExecutionPolicy Bypass -File C:\survey-system\deploy\backup-windows.ps1
#
#  زمان‌بندی خودکار هر شب ساعت ۲ بامداد (یک بار اجرا شود):
#    schtasks /Create /TN "SurveyBackup" /SC DAILY /ST 02:00 /TR ^
#      "powershell -ExecutionPolicy Bypass -File C:\survey-system\deploy\backup-windows.ps1"
#
#  خروجی: C:\survey-system\backups\survey-backup-<تاریخ-ساعت>.zip
#  آخرین ۱۴ پشتیبان نگه داشته می‌شود؛ بقیه خودکار پاک می‌شوند.
# ==============================================================

$ErrorActionPreference = "Stop"
$APPDIR   = "C:\survey-system"
$BACKUPS  = Join-Path $APPDIR "backups"
$DATADIR  = Join-Path $APPDIR "data"
$KEEP     = 14
$PG_ROOT  = "C:\Program Files\PostgreSQL"

# اتصال دیتابیس — همان پیش‌فرض سامانه (در run-server.bat هم می‌توانید عوض کنید)
$DB_USER  = "survey"
$DB_NAME  = "surveydb"
$DB_PASS  = "survey"

Write-Host " Survey System - backup" -ForegroundColor Cyan
if (-not (Test-Path $BACKUPS)) { New-Item -ItemType Directory -Path $BACKUPS | Out-Null }

$stamp  = Get-Date -Format "yyyyMMdd-HHmmss"
$work   = Join-Path $env:TEMP "survey-backup-$stamp"
New-Item -ItemType Directory -Path $work | Out-Null

# --- 1) دیتابیس PostgreSQL با pg_dump (فشرده و یکپارچه) ---
$pgBin = Get-ChildItem $PG_ROOT -Directory -ErrorAction SilentlyContinue |
    Sort-Object Name -Descending | Select-Object -First 1
if ($pgBin -and (Test-Path (Join-Path $pgBin.FullName "bin\pg_dump.exe"))) {
    $env:PGPASSWORD = $DB_PASS
    $dump = Join-Path $work "surveydb.dump"
    & (Join-Path $pgBin.FullName "bin\pg_dump.exe") -U $DB_USER -h 127.0.0.1 -p 5432 -Fc -f $dump $DB_NAME
    Remove-Item Env:PGPASSWORD
    Write-Host " [1/2] database dumped -> surveydb.dump ($([math]::Round((Get-Item $dump).Length/1KB)) KB)" -ForegroundColor Green
} else {
    # نصب SQLite: فایل data\survey.db همان دیتابیس است
    if (Test-Path (Join-Path $DATADIR "survey.db")) {
        Copy-Item (Join-Path $DATADIR "survey.db") (Join-Path $work "survey.db")
        Write-Host " [1/2] SQLite database copied (data\survey.db)" -ForegroundColor Green
    } else {
        Write-Host " [1/2] WARNING: no PostgreSQL and no data\survey.db found!" -ForegroundColor Yellow
    }
}

# --- 2) فایل‌های حیاتی data\ (کلید رمزنگاری، رمز اولیهٔ مدیر و ...) ---
Get-ChildItem $DATADIR -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -notlike "*.log" } |
    ForEach-Object { Copy-Item $_.FullName $work }
Write-Host " [2/2] data\ files copied (secret.key, ...)" -ForegroundColor Green

# --- بستهٔ نهایی zip ---
$outZip = Join-Path $BACKUPS "survey-backup-$stamp.zip"
Compress-Archive -Path (Join-Path $work "*") -DestinationPath $outZip -Force
Remove-Item $work -Recurse -Force
Write-Host " backup ready: $outZip ($([math]::Round((Get-Item $outZip).Length/1KB)) KB)" -ForegroundColor Cyan

# --- نگه‌داشتن آخرین ۱۴ پشتیبان ---
$old = Get-ChildItem $BACKUPS -Filter "survey-backup-*.zip" |
    Sort-Object Name -Descending | Select-Object -Skip $KEEP
$old | ForEach-Object { Remove-Item $_.FullName -Force; Write-Host " removed old: $($_.Name)" }
Write-Host " done." -ForegroundColor Cyan

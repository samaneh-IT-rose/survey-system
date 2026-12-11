# ==============================================================
#  Survey System - WINDOWS UPDATE SCRIPT  (v6 - foolproof)
#  Updates the app code on C:\survey-system.
#  WITHOUT touching: database (data\), logs, venv, run-server.bat
#
#  WHAT IS NEW IN app v1.15.1 (template full control - the fix):
#   - editing / deactivating / deleting / reordering questions of ALL
#     forms now SURVIVES service restarts and future updates.
#     (Before, the auto-sync brought back deleted questions, reverted
#     edits into duplicates and deactivated the questions you added.)
#   - the template dropdown now lists ALL forms, including the old
#     disabled phone form (marked "(غیرفعال)").
#   - template sync only ADDS genuinely missing official questions;
#     everything you customized is left untouched.
#  WHAT IS NEW IN app v1.15.0:
#   - labels «مسئول اجرایی» everywhere, service-type dropdown in
#     dashboard/records, criticisms section in the acute form, fixed
#     login eye icon, full template management (delete + form texts),
#     user delete button, «فرم‌ها» menu with نظرسنجی/پیگیری + 1605/نواتل.
#  WHAT IS NEW IN v6 (vs v5):
#   - step [7/7] seeds users with username = NATIONAL CODE and a
#     SHARED initial password (rose1234) - forced change at first
#     login. The role of each user is chosen AUTOMATICALLY from
#     the Excel sheet name (مسئولین اجرایی / مدیران کلینیک / مشاوران).
#   - new one-time step [7b]: resets the password of ALL existing
#     normal users to rose1234 and assigns the three group roles
#     based on each user's position. Runs ONCE (guarded by the
#     marker file data\rose1234.done) so passwords users pick
#     later are never reset again.
#   - the login page no longer shows the version number; check
#     http://127.0.0.1:3010/healthz instead.
#  WHAT IS NEW IN v5 (vs v4):
#   - step [7/7] seeds the official organization users from the
#     bundled Excel (app\seed_data\users_seed.xlsx) AFTER the
#     service has started. It is IDEMPOTENT: running it twice
#     never creates duplicate users (existing ones are skipped).
#  WHAT IS NEW IN v4 (vs v3):
#   - the form-template sync now runs AFTER the service has
#     started (step [6]). The new DB columns (form_keys/form_key)
#     are created by the app itself at startup, so running the
#     sync BEFORE the first start - like v3 did - always failed
#     with a scary but harmless "no such column" error.
#   - the app ALSO syncs the templates automatically at startup;
#     step [6] is just the final confirmation you can see.
#  WHAT IS NEW IN v3 (why your last update did not apply):
#   - v2 silently downloaded from GitHub when the local zip was not
#     found. The GitHub copy is OLD, so the server kept running the
#     old code (healthz without "version", cut logo on login).
#   - v3 NEVER downloads from GitHub. It only uses the local zip.
#   - v3 looks for the zip in more places: next to this script,
#     Downloads, Desktop, Documents, C:\survey-system, any user's
#     Downloads folder, or the path you pass with -ZipPath.
#   - v3 checks the version INSIDE the zip before installing
#     (an old zip is rejected instead of silently reverting).
#   - v3 asks /healthz after the restart and shows the REAL running
#     version, so you can see with your own eyes that it worked.
#
#  HOW TO USE:
#   1) put the new survey-system.zip anywhere (Desktop is fine)
#   2) right-click PowerShell -> Run as Administrator
#   3) powershell -ExecutionPolicy Bypass -File .\update-windows.ps1
#      (or:  .\update-windows.ps1 -ZipPath "C:\path\survey-system.zip")
# ==============================================================

param([string]$ZipPath = "")

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$APPDIR  = "C:\survey-system"
$BACKEND = 3010

Write-Host "==============================================" -ForegroundColor Cyan
Write-Host " Survey System - Update from LOCAL ZIP (v6)"   -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan

function Stop-WithError($msg) {
    Write-Host ""
    Write-Host "ERROR: $msg" -ForegroundColor Red
    Write-Host ""
    Pause
    exit 1
}

# ---------- 0) checks ----------
$wi = [Security.Principal.WindowsIdentity]::GetCurrent()
$wp = New-Object Security.Principal.WindowsPrincipal($wi)
if (-not $wp.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Stop-WithError "right-click PowerShell and choose 'Run as Administrator', then run this script again."
}
if (-not (Test-Path "$APPDIR\venv\Scripts\python.exe")) {
    Stop-WithError "$APPDIR\venv not found. Run install-windows.ps1 first."
}

# ---------- 1) find the NEW zip on disk (no GitHub download!) ----------
$candidates = New-Object System.Collections.Generic.List[string]
if ($ZipPath -ne "") { $candidates.Add($ZipPath) }
$candidates.Add((Join-Path $PSScriptRoot "survey-system.zip"))
$candidates.Add("$HOME\Downloads\survey-system.zip")
$candidates.Add("$HOME\Desktop\survey-system.zip")
$candidates.Add("$HOME\Documents\survey-system.zip")
$candidates.Add("C:\survey-system\survey-system.zip")
$candidates.Add((Join-Path (Get-Location).Path "survey-system.zip"))

$LOCALZIP = $null
foreach ($c in $candidates) {
    if ($c -and (Test-Path $c)) { $LOCALZIP = $c; break }
}
if (-not $LOCALZIP) {
    try {
        $found = Get-ChildItem "C:\Users\*\Downloads\survey-system.zip" -Force -ErrorAction SilentlyContinue |
                 Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($found) { $LOCALZIP = $found.FullName }
    } catch { }
}
if (-not $LOCALZIP) {
    Write-Host ""
    Write-Host "survey-system.zip was NOT FOUND on this computer." -ForegroundColor Red
    Write-Host ""
    Write-Host "Copy the new survey-system.zip (from the chat) to ONE of these folders:" -ForegroundColor Yellow
    Write-Host "  - Desktop" -ForegroundColor Yellow
    Write-Host "  - Downloads" -ForegroundColor Yellow
    Write-Host "  - C:\survey-system" -ForegroundColor Yellow
    Write-Host "then run this script again."
    Write-Host ""
    Write-Host "This script does NOT download from GitHub anymore, because the" -ForegroundColor Yellow
    Write-Host "GitHub copy is OLD and would silently undo your update." -ForegroundColor Yellow
    Pause
    exit 1
}
$zipItem = Get-Item $LOCALZIP
Write-Host ""
Write-Host (" zip found : " + $LOCALZIP) -ForegroundColor Green
Write-Host (" zip date  : " + $zipItem.LastWriteTime) -ForegroundColor Green

# ---------- 2) stop service ----------
Write-Host ">> [1/7] Stopping the service..."
cmd /c 'schtasks /End /TN "SurveySystem" >nul 2>&1'
Start-Sleep -Seconds 3

# ---------- 3) backup ----------
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backup = "C:\survey-backup-$stamp"
Write-Host ">> [2/7] Backing up current app to $backup ..."
New-Item -ItemType Directory -Path $backup -Force | Out-Null
Copy-Item "$APPDIR\app" "$backup\app" -Recurse -Force
if (Test-Path "$APPDIR\scripts") { Copy-Item "$APPDIR\scripts" "$backup\scripts" -Recurse -Force }

# ---------- 4) extract, verify version, copy ----------
Write-Host ">> [3/7] Preparing the new code..."
$zip = "$env:TEMP\survey-update.zip"
$ex  = "$env:TEMP\ss_update"
Copy-Item $LOCALZIP $zip -Force
if (Test-Path $ex) { Remove-Item $ex -Recurse -Force }
Expand-Archive $zip $ex -Force

# detect layout: files at zip root, or inside one wrapper folder
if (Test-Path "$ex\app") {
    $src = $ex
} else {
    $cand = Get-ChildItem $ex -Directory | Select-Object -First 1
    if ($cand -and (Test-Path (Join-Path $cand.FullName "app"))) {
        $src = $cand.FullName
    } else {
        Stop-WithError "could not find 'app' folder inside the zip. Send this screen to the developer."
    }
}

# version guard: an OLD zip is rejected BEFORE it can revert the server
$zipVersion = ""
$zipCfg = Join-Path $src "app\config.py"
if (Test-Path $zipCfg) {
    $cfgText = Get-Content $zipCfg -Raw
    if ($cfgText -match 'APP_VERSION\s*=\s*"([^"]+)"') { $zipVersion = $Matches[1] }
}
if (-not $zipVersion) {
    Write-Host ""
    Write-Host "This zip is OLD (it has no version marker)." -ForegroundColor Red
    Write-Host "The server was NOT changed. Get the NEW survey-system.zip" -ForegroundColor Yellow
    Write-Host "from the chat and run this script again." -ForegroundColor Yellow
    Pause
    exit 1
}
Write-Host (" zip version: " + $zipVersion) -ForegroundColor Green

Write-Host ">> [4/7] Copying new files..."
robocopy "$src\app" "$APPDIR\app" /MIR /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { Stop-WithError "robocopy failed on app (code $LASTEXITCODE)" }
if (Test-Path "$src\scripts") { robocopy "$src\scripts" "$APPDIR\scripts" /MIR /NFL /NDL /NJH /NJS | Out-Null }
if (Test-Path "$src\deploy")  { robocopy "$src\deploy"  "$APPDIR\deploy"  /MIR /NFL /NDL /NJH /NJS | Out-Null }
Copy-Item "$src\requirements.txt" "$APPDIR\requirements.txt" -Force
if (Test-Path "$src\README.md") { Copy-Item "$src\README.md" "$APPDIR\README.md" -Force }
Remove-Item $ex -Recurse -Force

# ---------- 5) restart + REAL version check ----------
# NOTE: the form-template sync moved to step [6] AFTER the start:
# the app creates the new DB columns (form_keys/form_key) at startup,
# so the sync can only succeed once the server has started once.
Write-Host ">> [5/7] Restarting the service..."
cmd /c 'schtasks /Run /TN "SurveySystem" >nul 2>&1'
Write-Host "   Waiting for server to start..."
Start-Sleep -Seconds 20

$ok = $false
foreach ($try in 1..2) {
    try {
        $r = Invoke-WebRequest "http://127.0.0.1:$BACKEND/healthz" -UseBasicParsing -TimeoutSec 15
        $j = $r.Content | ConvertFrom-Json
        if ($j.version) {
            Write-Host ""
            Write-Host ("   Server is UP - running version: " + $j.version) -ForegroundColor Green
            if ($j.version -eq $zipVersion) {
                Write-Host "   SUCCESS: the new version is really running now." -ForegroundColor Green
            } else {
                Write-Host ("   WARNING: expected " + $zipVersion + " but server says " + $j.version) -ForegroundColor Yellow
            }
        } else {
            Write-Host ""
            Write-Host "   Server answered WITHOUT a version -> OLD code is still running!" -ForegroundColor Red
            Write-Host "   Send this screen to the developer." -ForegroundColor Red
        }
        $ok = $true
        break
    } catch {
        if ($try -eq 1) {
            Write-Host "   Server did not answer yet - waiting 20 more seconds..." -ForegroundColor Yellow
            Start-Sleep -Seconds 20
        }
    }
}
if (-not $ok) {
    Write-Host ""
    Write-Host "   ERROR: server did not start. Last log lines:" -ForegroundColor Red
    Get-Content "$APPDIR\logs\server.log" -Tail 30 -ErrorAction SilentlyContinue
    Write-Host ""
    Write-Host ("   To rollback: copy " + $backup + "\app over " + $APPDIR + "\app and restart SurveySystem.") -ForegroundColor Yellow
} else {
    # ---------- 6) همگام‌سازی الگوی فرم (بعد از استارت، وقتی ستون‌های جدید ساخته شده‌اند) ----------
    # متن‌های الگو در دیتابیس سرور زندگی می‌کنند؛ سؤال‌های قدیمی حذف نمی‌شوند،
    # فقط غیرفعال می‌شوند و پاسخ‌های رکوردهای قبلی سالم می‌مانند.
    # خود برنامه هم در استارت همین همگام‌سازی را انجام می‌دهد — این گام تأیید نهایی است.
    Write-Host ">> [6/7] Syncing the form template (new questions & contact statuses)..."
    $py = "$APPDIR\venv\Scripts\python.exe"
    if (Test-Path $py) {
        & $py "$APPDIR\scripts\update_template.py"
        if ($LASTEXITCODE -ne 0) {
            Write-Host "   WARNING: template sync had an error - the app still runs." -ForegroundColor Yellow
            Write-Host "   Run manually:  cd C:\survey-system ; venv\Scripts\python scripts\update_template.py" -ForegroundColor Yellow
        }
    } else {
        Write-Host "   venv python not found - skipping template sync." -ForegroundColor Yellow
    }

    # ---------- 7) seed کاربران سازمانی از فایل رسمی اکسل (idempotent) ----------
    # فایل رسمی داخل ZIP است: app\seed_data\users_seed.xlsx (دو شیت:
    # مسئولین اجرایی + مدیران کلینیک). اجرای دوباره هیچ کاربر تکراری نمی‌سازد.
    # نام کاربری هر کاربر = کد ملی؛ رمز اولیه همه = rose1234 (تغییر اجباری
    # در اولین ورود)؛ نقش هر کاربر = خودکار بر اساس نام شیت اکسل (1.13.0).
    Write-Host ">> [7/7] Seeding organization users from the bundled Excel..."
    $seedXlsx = "$APPDIR\app\seed_data\users_seed.xlsx"
    if (Test-Path $py) {
        if (Test-Path $seedXlsx) {
            Push-Location $APPDIR
            $env:SURVEY_DATABASE_URL = "sqlite:///C:/survey-system/data/survey.db"
            & $py -m app.seed_users --file "app\seed_data\users_seed.xlsx" --role auto --password-mode fixed --fixed-password rose1234
            Pop-Location
            Write-Host "   Users above are now in the system. Username = National ID," -ForegroundColor Green
            Write-Host "   initial password = rose1234 (must be changed at first login)," -ForegroundColor Green
            Write-Host "   role comes from the Excel sheet (executive/clinic-manager/...)" -ForegroundColor Green
            Write-Host "   and every user sees ONLY their own province's records." -ForegroundColor Green
        } else {
            Write-Host "   users_seed.xlsx not found in this zip - skipping seed." -ForegroundColor Yellow
        }
    } else {
        Write-Host "   venv python not found - skipping user seed." -ForegroundColor Yellow
    }

    # ---------- 7b) مهاجرت یک‌بارهٔ نسخهٔ 1.13.0: رمز rose1234 + نقش گروه‌ها ----------
    # فقط یک‌بار اجرا می‌شود (نشانگر data\rose1234.done) تا رمزی که کاربران
    # بعداً برای خودشان می‌سازند در به‌روزرسانی‌های بعدی خراب نشود.
    Write-Host ">> [7b] One-time password reset + group roles (v1.13.0)..."
    $roseMarker = "$APPDIR\data\rose1234.done"
    if (Test-Path $py) {
        if (Test-Path $roseMarker) {
            Write-Host "   already done before - skipped (marker: data\rose1234.done)." -ForegroundColor Gray
        } else {
            Push-Location $APPDIR
            $env:SURVEY_DATABASE_URL = "sqlite:///C:/survey-system/data/survey.db"
            & $py -m app.rose_migrate --password rose1234
            $ok = ($LASTEXITCODE -eq 0)
            Pop-Location
            if ($ok) {
                New-Item -Path $roseMarker -ItemType File -Force | Out-Null
                Write-Host "   All normal users now log in with rose1234 and pick a" -ForegroundColor Green
                Write-Host "   new password right after. Admin password was NOT changed." -ForegroundColor Green
            } else {
                Write-Host "   WARNING: rose_migrate reported an error - run it manually:" -ForegroundColor Yellow
                Write-Host "     cd C:\survey-system ; set SURVEY_DATABASE_URL=sqlite:///C:/survey-system/data/survey.db ; venv\Scripts\python -m app.rose_migrate" -ForegroundColor Yellow
            }
        }
    } else {
        Write-Host "   venv python not found - skipping one-time migration." -ForegroundColor Yellow
    }

    Write-Host ""
    Write-Host "  NOW OPEN THE APP and press Ctrl+F5 on the login page:" -ForegroundColor Yellow
    Write-Host ("    http://127.0.0.1:" + $BACKEND + "/app/login") -ForegroundColor Yellow
    Write-Host "  The running version is shown by this URL (the login page no longer shows it):" -ForegroundColor Yellow
    Write-Host ("    http://127.0.0.1:" + $BACKEND + "/healthz") -ForegroundColor Yellow
    Write-Host "  If you forgot a password, in PowerShell:" -ForegroundColor Gray
    Write-Host "    cd C:\survey-system" -ForegroundColor Gray
    Write-Host "    venv\Scripts\python scripts\reset_password.py --list" -ForegroundColor Gray
    Write-Host "    venv\Scripts\python scripts\reset_password.py admin" -ForegroundColor Gray
    Write-Host "  To re-run the user seed any time (safe, no duplicates):" -ForegroundColor Gray
    Write-Host "    cd C:\survey-system" -ForegroundColor Gray
    Write-Host "    set SURVEY_DATABASE_URL=sqlite:///C:/survey-system/data/survey.db" -ForegroundColor Gray
    Write-Host "    venv\Scripts\python -m app.seed_users" -ForegroundColor Gray
    Write-Host "  (your old survey records are all safe)" -ForegroundColor Gray
}
Write-Host ""
Pause

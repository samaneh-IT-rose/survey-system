# ==============================================================
#  Survey System - WINDOWS UPDATE SCRIPT
#  (v8 - DESKTOP EDITION: put this file and survey-system.zip
#   together ON THE DESKTOP and just run it - no cd needed)
#  Updates the app code on C:\survey-system.
#  WITHOUT touching: database (data\), logs, venv, run-server.bat
#
#  WHAT IS NEW IN app v1.21.0 (fix "you do not have access to this form type"):
#   - ROOT CAUSE: users with an EXPLICIT allowed-forms list did not get the
#     NEW workshop form when v1.20.0 added it, so clicking it (from an old
#     open tab or a direct URL) produced a raw JSON error 403.
#   - FIX 1 (migration): on startup the app now records the known form keys
#     in a small app_meta table; any NEW form key is granted AUTOMATICALLY to
#     every restricted user's allowed-forms list (idempotent, one-time).
#     Admin can still revoke it later from the Users page. This also applies
#     to future new forms automatically.
#   - FIX 2 (friendly errors): instead of raw JSON, the user now gets a clear
#     Persian HTML page: "این فرم برای حساب کاربری شما باز نشده است" with the
#     form name and how to fix it (ask the admin to tick it in Users page);
#     unknown form URLs get a friendly 404 page too.
#   - FIX 3 (found in full review): the external API (POST /app/api/v1/surveys)
#     crashed (500) on workshop records, dropped optional fields and tracking
#     codes - it now shares ONE save routine with the web UI, so records from
#     both paths are identical (all fields + TR- tracking code + correct scale).
#   - FIX 4 (found in full review): the workshop's own fields (workshop title,
#     professor, date, location, info sources) were missing from Data Extract;
#     they now appear with [کارگاه آموزشی] columns and in the extract Excel.
#   - after start, healthz must show "version":"1.21.0","schema":"5".
#
#  WHAT IS NEW IN app v1.20.1 (login page = the client's EXACT artwork):
#   - the login card is no longer a hand-made SVG approximation. The client's
#     original branding file (lolginform2.jpg) is now used AS IS: the stained
#     glass dome, the thin pink bag-shaped frame, the rose logo and the
#     «راه زندگی» text are all pixels of the client's own file
#     (app\static\img\login-card.jpg). Nothing about the frame is re-drawn
#     or restyled - same size, same look, same features.
#   - only the username/password fields and the #E77F8F button are placed on
#     the white area inside the frame (percentage-positioned, the image keeps
#     its exact aspect ratio on desktop and mobile; print crop marks that were
#     outside the artwork were removed, the branding itself is untouched).
#
#  WHAT IS NEW IN app v1.20.0 (eight client items - login/forms/tracking/viewas):
#   - login fix: usernames stored WITHOUT the leading zero (Excel treated the
#     national code as a number) now log in with the FULL code - all reasonable
#     variants are tried; the password itself is never changed on login and is
#     never written to any log.
#   - Sistan-Baluchestan: forms assignment/filtering now uses the FIXED
#     province ID (users.province_id, auto-filled and self-healing), plus
#     softer name matching (Arabic characters, extra words, swapped order).
#   - NEW form: «فرم ارزشیابی کارگاه‌های آموزشی» exactly per the client's
#     Word file (4 header fields, 15 questions عالی/خوب/متوسط/ضعیف, info
#     sources multi-choice) + optional «انتقادات و پیشنهادات» shown in full
#     in details and PDF; same official print template and A4 rules.
#   - TRACKING CODE for every submitted answer in ALL forms (TR-XXXXXXXX):
#     shown in the success message, record details and PDF; issued for old
#     records too without changing their content; never changes afterwards.
#   - «مشاهده به‌عنوان استان»: the admin opens a province user's panel
#     READ-ONLY via a signed cookie - the user's password is untouched, no
#     forced change message, start/end logged in the activity log.
#   - the «نمایش رمز» button is replaced by a «رمز عبور / بازنشانی» dialog:
#     current password visible to the admin + one-click «ارسال درخواست
#     بازنشانی رمز» with clear request status; no more dead-end «نامشخص».
#   - NEW login page per the client's design (lolginform2): title above the
#     frame, pastel dome art, fields inside the crescent frame, rose logo at
#     the bottom, login button exactly #E77F8F with dark high-contrast text.
#  WHAT IS NEW IN script v7 (vs v6) - fixes the false "server did not start":
#   - v6 hardcoded port 3010 for the health check. On servers where the app
#     listens on 8090 (like yours), the new version came up fine but the
#     script kept knocking on the wrong door and printed a scary
#     "ERROR: server did not start". v7 AUTO-DETECTS the real port
#     (run-server.bat is read, then 8090 and 3010 are both checked).
#   - the stop step now WAITS until the old python process really releases
#     the port (schtasks /End can lag) and force-stops it if it lingers.
#   - the start step waits up to 2 minutes (first boot after an update can
#     be slow) and reports the REAL running version from /healthz.
#  WHAT IS NEW IN app v1.19.1: no app-behavior change - the version number
#   was bumped only so /healthz proves THIS zip is really the installed one.
#  WHAT IS NEW IN app v1.19.0 (remaining audit-doc items applied):
#   - the Word audit document (survey_system_technical_audit_fa.docx)
#     was cross-checked item by item. Items already done in v1.17.0
#     were NOT touched (API-key scopes, no fixed admin password,
#     signup off, Secure cookie, login throttling, healthz DB check,
#     pinned requirements). The remaining items are applied now:
#   - APP-04 Excel formula injection: exported cells whose text starts
#     with = + - @ can no longer run as a formula - they are stored as
#     safe text (verified by an automated test with =HYPERLINK payloads).
#   - item 3-6 schema versioning: the database schema version is now
#     recorded in a schema_version table on every start (idempotent)
#     and reported by /healthz as the new "schema" field.
#   - data\secret.key is created with 0600 permissions (POSIX).
#   - OPS-01 backup/restore: new deploy\backup-windows.ps1 (pg_dump of
#     PostgreSQL + critical data\ files incl. secret.key, keeps the
#     last 14 backups, schedulable via schtasks) + deploy\BACKUP-README.md
#     with tested restore steps + deploy\.env.example documenting all
#     environment variables without real secrets.
# #  WHAT IS NEW IN app v1.18.0 (users-page filter + password-view fix):
#   - the FILTER BAR is back on the Users page (by request):
#     filter by PROVINCE, by NAME or NATIONAL ID (Persian/Arabic digits
#     are understood), and by ROLE. Live filtering + «حذف فیلتر» reset
#     and a "showing X of Y users" counter.
#   - root cause of «نمایش رمز = نامشخص» fixed: when a user whose
#     password was set before v1.17.0 logs in successfully ONCE, the
#     recoverable (encrypted) copy is stored automatically - from then
#     on the admin can see their password in «نمایش رمز».
#   - no more dead end: if a password still cannot be recovered, the
#     password dialog now offers one-click «بازنشانی رمز و نمایش» -
#     it resets to rose1234 (user must pick a new one at next login)
#     and shows the password immediately.
#  WHAT IS NEW IN app v1.17.0 (reported-bug fixes + audit doc):
#   - کهگیلویه و بویراحمد county list fixed: soft province-name
#     matching (Excel spelling «کهگیلویه و بویر احمد» etc.) + startup
#     auto-heal of user province names; unknown names no longer 403.
#   - MOBILE responsive: sticky save bar at the bottom of forms (the
#     save button is always visible), compact mobile tables, larger
#     touch fields, full-width dialogs.
#   - works on old PC browsers: all JS rewritten from async/await to
#     Promise chains + polyfills.
#   - login: Persian/Arabic digits in username are normalized, a
#     password typed with a Persian keyboard layout is understood
#     (rose1234 -> قخثس۱۲۳۴), helpful error messages, failed-attempt
#     throttling (8 per 5 min), Secure cookie on HTTPS.
#   - admin can VIEW user passwords (encrypted column users.password_enc,
#     key from data\secret.key; every view is logged as password_viewed).
#   - audit-doc items: API-key scopes with UI checkboxes, no fixed
#     admin bootstrap password (random or SURVEY_ADMIN_PASSWORD,
#     delivered via data\admin_initial_password.txt), public signup
#     off by default, healthz checks the database, Same-Origin guard
#     for POST/PATCH/PUT/DELETE, pinned requirements.txt.
#  WHAT IS NEW IN app v1.16.0 (independent questions for EVERY form):
#   - every form now has its OWN questions and contact statuses.
#     Editing / deleting / adding a question in one form (1605, Navatel,
#     phone-old, individual, group) no longer changes any other form.
#   - the Navatel form no longer contains «سهولت دسترسی به سامانه» and
#     «نحوه پاسخگویی» (removed by request) - it now starts with 6 questions.
#   - existing recorded answers are safely re-pointed to the new
#     per-form rows: old records still print correctly and the
#     dashboard keeps counting them.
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
#  HOW TO USE (Desktop):
#   1) put survey-system.zip ON THE DESKTOP, next to this file
#   2) right-click this file -> "Run with PowerShell"
#      (if Windows asks about the policy, choose [1] Yes / Allow)
#   OR, from an Administrator PowerShell:
#      cd ([Environment]::GetFolderPath('Desktop'))
#      powershell -ExecutionPolicy Bypass -File .\update-windows.ps1
#   The zip is looked for HERE (in this order):
#      YOUR Desktop (the REAL one - OneDrive included), next to
#      this file, Downloads, Documents, C:\survey-system, and
#      every user's Desktop/Downloads as a last resort.
#   (or:  .\update-windows.ps1 -ZipPath "C:\path\survey-system.zip")
# ==============================================================

param([string]$ZipPath = "")

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$APPDIR  = "C:\survey-system"
$BACKEND = 3010

# --- v7: candidate ports, best guess first (run-server.bat wins) ---
$PORTS = New-Object System.Collections.Generic.List[int]
$PORTS.Add(8090)
$PORTS.Add(3010)
$runbat = Join-Path $APPDIR "run-server.bat"
if (Test-Path $runbat) {
    try {
        $batText = Get-Content $runbat -Raw
        if ($batText -match '--port\s+([0-9]+)') {
            $pp = [int]$Matches[1]
            if (-not $PORTS.Contains($pp)) { $PORTS.Insert(0, $pp) }
        }
        if ($batText -match '(?m)^\s*set\s+PORT=([0-9]+)') {
            $pp2 = [int]$Matches[1]
            if (-not $PORTS.Contains($pp2)) { $PORTS.Insert(0, $pp2) }
        }
    } catch { }
}

Write-Host "==============================================" -ForegroundColor Cyan
Write-Host " Survey System - Update from LOCAL ZIP (v8 - Desktop)" -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan

function Stop-WithError($msg) {
    Write-Host ""
    Write-Host "ERROR: $msg" -ForegroundColor Red
    Write-Host ""
    Pause
    exit 1
}

function Get-ListenerPid([int]$Port) {
    # PID of the process LISTENING on $Port (0 = nobody)
    try {
        $c = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
             Select-Object -First 1
        if ($c) { return [int]$c.OwningProcess }
    } catch { }
    try {
        $lines = netstat -ano | Select-String (":$Port\s")
        foreach ($l in $lines) {
            if ("" + $l -match "LISTENING\s+(\d+)\s*$") { return [int]$Matches[1] }
        }
    } catch { }
    return 0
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
# v8: the REAL Desktop first. On Windows 10/11 the Desktop is often
# moved into OneDrive (C:\Users\<name>\OneDrive\Desktop), and the
# plain "$HOME\Desktop" guess silently misses it. GetFolderPath
# always returns the folder Windows REALLY uses, OneDrive or not.
$realDesktop = ""
try { $realDesktop = [Environment]::GetFolderPath("Desktop") } catch { }

$candidates = New-Object System.Collections.Generic.List[string]
if ($ZipPath -ne "") { $candidates.Add($ZipPath) }
if ($realDesktop) { $candidates.Add((Join-Path $realDesktop "survey-system.zip")) }
$candidates.Add("$HOME\Desktop\survey-system.zip")
$candidates.Add("$HOME\OneDrive\Desktop\survey-system.zip")
if ($PSScriptRoot) { $candidates.Add((Join-Path $PSScriptRoot "survey-system.zip")) }
$candidates.Add("$HOME\Downloads\survey-system.zip")
$candidates.Add("$HOME\Documents\survey-system.zip")
$candidates.Add("C:\survey-system\survey-system.zip")
$candidates.Add((Join-Path (Get-Location).Path "survey-system.zip"))

$LOCALZIP = $null
foreach ($c in $candidates) {
    if ($c -and (Test-Path $c)) { $LOCALZIP = $c; break }
}
if (-not $LOCALZIP) {
    $found = @()
    try { $found += Get-ChildItem "C:\Users\*\Desktop\survey-system.zip" -Force -ErrorAction SilentlyContinue } catch { }
    try { $found += Get-ChildItem "C:\Users\*\OneDrive\Desktop\survey-system.zip" -Force -ErrorAction SilentlyContinue } catch { }
    try { $found += Get-ChildItem "C:\Users\*\OneDrive\*\Desktop\survey-system.zip" -Force -ErrorAction SilentlyContinue } catch { }
    try { $found += Get-ChildItem "C:\Users\*\Downloads\survey-system.zip" -Force -ErrorAction SilentlyContinue } catch { }
    $found = @($found | Where-Object { $_ })
    if ($found.Count -gt 0) {
        $LOCALZIP = ($found | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
    }
}
if (-not $LOCALZIP) {
    Write-Host ""
    Write-Host "survey-system.zip was NOT FOUND on this computer." -ForegroundColor Red
    Write-Host ""
    Write-Host "Copy the new survey-system.zip (from the chat) to ONE of these folders:" -ForegroundColor Yellow
    if ($realDesktop) {
        Write-Host ("  - YOUR DESKTOP is: " + $realDesktop) -ForegroundColor Yellow
    } else {
        Write-Host "  - Desktop" -ForegroundColor Yellow
    }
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

# v7: schtasks /End can lag behind - wait (max 30s) until the old server
# really releases its port; force-stop a lingering python process.
$stuckPid = 0
$stuckPort = 0
$stopDeadline = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $stopDeadline) {
    $stuckPid = 0
    foreach ($p in $PORTS) {
        $procId = Get-ListenerPid $p
        if ($procId -gt 0) { $stuckPid = $procId; $stuckPort = $p; break }
    }
    if ($stuckPid -eq 0) { break }
    Start-Sleep -Seconds 2
}
if ($stuckPid -gt 0) {
    $pname = ""
    try { $pname = (Get-Process -Id $stuckPid -ErrorAction Stop).ProcessName } catch { }
    if ($pname -match "python") {
        Write-Host ("   old server still holds port " + $stuckPort + " (PID " + $stuckPid + ") - stopping it...") -ForegroundColor Yellow
        try { Stop-Process -Id $stuckPid -Force -ErrorAction Stop } catch { }
        Start-Sleep -Seconds 2
    } else {
        Write-Host ("   WARNING: port " + $stuckPort + " is used by '" + $pname + "' (PID " + $stuckPid + ") - left untouched.") -ForegroundColor Yellow
    }
}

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
Write-Host "   Waiting for the server to start (up to 2 minutes)..."

$ok = $false
$foundPort = 0
$startDeadline = (Get-Date).AddSeconds(120)
$retriedOnce = $false
while ((Get-Date) -lt $startDeadline) {
    foreach ($p in $PORTS) {
        try {
            $r = Invoke-WebRequest ("http://127.0.0.1:" + $p + "/healthz") -UseBasicParsing -TimeoutSec 4
            $j = $r.Content | ConvertFrom-Json
            if ($j.version) {
                $foundPort = $p
                Write-Host ""
                Write-Host ("   Server is UP on port " + $p + " - running version: " + $j.version) -ForegroundColor Green
                if ($j.version -eq $zipVersion) {
                    Write-Host "   SUCCESS: the new version is really running now." -ForegroundColor Green
                    $ok = $true
                } else {
                    Write-Host ("   WARNING: expected " + $zipVersion + " but server says " + $j.version) -ForegroundColor Yellow
                    if (-not $retriedOnce) {
                        $retriedOnce = $true
                        Write-Host "   Stopping the OLD process and starting again..." -ForegroundColor Yellow
                        $oldPid = Get-ListenerPid $p
                        if ($oldPid -gt 0) { try { Stop-Process -Id $oldPid -Force -ErrorAction Stop } catch { } }
                        Start-Sleep -Seconds 3
                        cmd /c 'schtasks /End /TN "SurveySystem" >nul 2>&1'
                        Start-Sleep -Seconds 2
                        cmd /c 'schtasks /Run /TN "SurveySystem" >nul 2>&1'
                    }
                }
            } else {
                Write-Host ""
                Write-Host "   Server answered WITHOUT a version -> OLD code is still running!" -ForegroundColor Red
                Write-Host "   Send this screen to the developer." -ForegroundColor Red
            }
        } catch { }
        if ($ok) { break }
    }
    if ($ok) { break }
    Start-Sleep -Seconds 5
}
if (-not $ok) {
    Write-Host ""
    Write-Host ("   ERROR: script could not confirm the new version. Port(s) tried: " + ($PORTS -join ", ") + ".") -ForegroundColor Red
    Write-Host "   Last log lines:" -ForegroundColor Red
    Get-Content "$APPDIR\logs\server.log" -Tail 30 -ErrorAction SilentlyContinue
    Write-Host ""
    Write-Host "   NOTE: if the log above shows 'Uvicorn running on http://...' the server" -ForegroundColor Yellow
    Write-Host "   IS actually running - open http://127.0.0.1:<that-port>/healthz in a browser." -ForegroundColor Yellow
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
    $hintPort = $foundPort
    if ($hintPort -eq 0) { $hintPort = $PORTS[0] }
    Write-Host "  NOW OPEN THE APP and press Ctrl+F5 on the login page:" -ForegroundColor Yellow
    Write-Host ("    http://127.0.0.1:" + $hintPort + "/app/login") -ForegroundColor Yellow
    Write-Host "  The running version is shown by this URL (the login page no longer shows it):" -ForegroundColor Yellow
    Write-Host ("    http://127.0.0.1:" + $hintPort + "/healthz") -ForegroundColor Yellow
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

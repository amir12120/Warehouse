# حذف برنامهٔ حسابداری و انبارداری امیر
# اطلاعات فروشگاه به‌صورت پیش‌فرض پاک نمی‌شود تا اشتباهی از دست نرود.

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$AppName = 'برنامه حسابداری و انبارداری امیر'
$AppNameConsole = 'Amir Hesab (Warehouse & Accounting)'
$Slug = 'AmirHesab'
# 'full' یا 'demo'؛ اسکریپت ساخت برای بستهٔ دمو همین خط را عوض می‌کند.
$Edition = 'full'
$Target = Join-Path $env:LOCALAPPDATA "Programs\$Slug"
$DataDir = Join-Path $env:LOCALAPPDATA $Slug
$ShortcutNames = @('حسابداری و انبارداری امیر', 'AmirHesab')

Write-Host ""
Write-Host "=== Uninstalling $AppNameConsole ===" -ForegroundColor Yellow
Write-Host ""

Get-Process -Name 'AmirHesab' -ErrorAction SilentlyContinue | ForEach-Object {
    try { $_.Kill() } catch { }
}
Start-Sleep -Milliseconds 400

Write-Host "   Removing shortcuts..." -ForegroundColor Cyan
$folders = @(
    (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'),
    ([Environment]::GetFolderPath('Desktop'))
)
foreach ($folder in $folders) {
    foreach ($name in $ShortcutNames) {
        $path = Join-Path $folder "$name.lnk"
        if (Test-Path $path) {
            Remove-Item $path -Force -ErrorAction SilentlyContinue
        }
    }
}

Write-Host "   Removing the Windows registration..." -ForegroundColor Cyan
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$Slug"
if (Test-Path $uninstallKey) { Remove-Item $uninstallKey -Recurse -Force }

# نسخهٔ اصلی نصب نیست (Edition خالی)؛ تاریخ شروع مهلت دمو عمداً می‌ماند تا
# نصب دوبارهٔ دمو مهلت تازه به کاربر ندهد.
$stateKey = 'HKCU:\Software\AmirHesab'
$trialStart = ''
if (Test-Path $stateKey) {
    try { $trialStart = [string](Get-ItemProperty -Path $stateKey -ErrorAction Stop).TrialStart } catch { }
    Set-ItemProperty -Path $stateKey -Name 'Edition' -Value '' -ErrorAction SilentlyContinue
}
$anchorFile = Join-Path (Join-Path $env:APPDATA $Slug) 'install.json'
if (Test-Path $anchorFile) {
    try {
        $anchor = Get-Content -Raw -Encoding UTF8 $anchorFile | ConvertFrom-Json
        if ($anchor.trial_start -and ((-not $trialStart) -or ([string]$anchor.trial_start) -lt $trialStart)) {
            $trialStart = [string]$anchor.trial_start
        }
    } catch { }
    $payload = [pscustomobject]@{ edition = ''; trial_start = $trialStart; installed_at = '' } | ConvertTo-Json -Compress
    try { [System.IO.File]::WriteAllText($anchorFile, $payload, (New-Object System.Text.UTF8Encoding($false))) } catch { }
}

Write-Host ""
if ($Edition -eq 'demo') {
    # اطلاعات نسخهٔ آزمایشی با حذف آن پاک می‌شود (خواستهٔ فروشنده دمو).
    if (Test-Path $DataDir) {
        Remove-Item $DataDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "   Demo data deleted." -ForegroundColor Red
    }
} else {
Write-Host "   Your shop data (products, invoices, profits, backups) is here:" -ForegroundColor Yellow
Write-Host "   $DataDir" -ForegroundColor Yellow
$answer = Read-Host 'Delete this data too? (no = keep it for a later install) [yes/no]'
if ($answer -match '^(y|Y|yes|YES|ب|بله|آری)') {
    if (Test-Path $DataDir) {
        Remove-Item $DataDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "   Data deleted." -ForegroundColor Red
    }
} else {
    Write-Host "   Data kept. (Tip: keep a backup copy of that folder.)" -ForegroundColor Green
}
}

Write-Host "   Removing program files..." -ForegroundColor Cyan
if (Test-Path $Target) {
    # پوشه چند لحظه بعد پاک می‌شود تا خود فایل حذف هم پاک شود
    Start-Process -FilePath 'cmd.exe' `
        -ArgumentList "/c timeout /t 2 /nobreak >nul & rd /s /q `"$Target`"" `
        -WindowStyle Hidden
}

Write-Host ""
Write-Host "   [OK] The app was removed." -ForegroundColor Green
Start-Sleep -Seconds 1

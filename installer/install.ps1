# نصب برنامهٔ حسابداری و انبارداری امیر
# این اسکریپت نیازی به دسترسی مدیر ندارد: برنامه در پوشهٔ کاربر نصب می‌شود.
#
# -Silent : برای به‌روزرسانی از داخل برنامه. هیچ سؤالی نمی‌پرسد، برنامه را
#           خودکار اجرا نمی‌کند و در پایان کد خروج ۰ (موفق) یا ۱ (ناموفق) می‌دهد.
#           به‌روزرسان پس از پایان، خودش برنامه را دوباره باز می‌کند.
param([switch]$Silent)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$AppName = 'برنامه حسابداری و انبارداری امیر'
# نام انگلیسی فقط برای پیام‌های کنسول؛ پنجرهٔ cmd فارسی را درست نشان نمی‌دهد.
$AppNameConsole = 'Amir Hesab (Warehouse & Accounting)'
$Slug = 'AmirHesab'
$Version = '1.6.0'
$Source = Join-Path $PSScriptRoot 'app'
$Target = Join-Path $env:LOCALAPPDATA "Programs\$Slug"
$DataDir = Join-Path $env:LOCALAPPDATA $Slug
$ShortcutName = 'حسابداری و انبارداری امیر'   # نام میانبری که کاربر می‌بیند
$ShortcutAscii = 'AmirHesab'

function Write-Step($text) { Write-Host "   $text" -ForegroundColor Cyan }

# عکس‌برداری از فایل اطلاعات قبل از نصب نسخهٔ جدید.
# فایل‌های -wal و -shm هم کپی می‌شوند تا حتی اگر برنامه درست بسته نشده باشد
# هیچ سطری از اطلاعات کاربر جا نماند.
function Backup-DataBeforeUpdate {
    $dbFile = Join-Path $DataDir 'amirhesab.db'
    if (-not (Test-Path $dbFile)) { return $null }
    $backupDir = Join-Path $DataDir "backups\before-update-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
    Copy-Item $dbFile $backupDir -Force
    foreach ($suffix in @('-wal', '-shm')) {
        $side = "$dbFile$suffix"
        if (Test-Path $side) { Copy-Item $side $backupDir -Force }
    }
    return $backupDir
}

# میانبر را اول با نام انگلیسی می‌سازد و بعد با API یونیکد تغییر نام می‌دهد؛
# این روش در ویندوزهایی که زبان سیستم فارسی نیست هم نام فارسی را درست می‌سازد.
function New-Shortcut($Folder, $TargetPath, $WorkingDir, $IconPath, $Description) {
    if (-not (Test-Path $Folder)) { return $false }
    $tempPath = Join-Path $Folder "$ShortcutAscii.tmp.lnk"
    $finalPath = Join-Path $Folder "$ShortcutName.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($tempPath)
    $link.TargetPath = $TargetPath
    $link.WorkingDirectory = $WorkingDir
    $link.IconLocation = $IconPath
    $link.Description = $Description
    $link.Save()
    if (Test-Path $finalPath) { Remove-Item $finalPath -Force -ErrorAction SilentlyContinue }
    [System.IO.File]::Move($tempPath, $finalPath)
    return (Test-Path $finalPath)
}

# نسخهٔ قبلی (اگر برنامه از قبل نصب است)
$exeTarget = Join-Path $Target 'AmirHesab.exe'
$IsUpdate = Test-Path $exeTarget
$OldVersion = ''
if ($IsUpdate) {
    $uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$Slug"
    if (Test-Path $uninstallKey) {
        $OldVersion = (Get-ItemProperty -Path $uninstallKey -Name 'DisplayVersion' `
            -ErrorAction SilentlyContinue).DisplayVersion
    }
}

Write-Host ""
Write-Host "===============================================" -ForegroundColor Green
if ($IsUpdate) {
    Write-Host "   UPDATING $AppNameConsole" -ForegroundColor Green
} else {
    Write-Host "   INSTALLING $AppNameConsole" -ForegroundColor Green
}
Write-Host "===============================================" -ForegroundColor Green
Write-Host ""

if (-not (Test-Path (Join-Path $Source 'AmirHesab.exe'))) {
    Write-Host 'The "app" folder was not found next to this installer.' -ForegroundColor Red
    Write-Host "Please extract the whole setup zip first, then run install.cmd again." -ForegroundColor Red
    if (-not $Silent) { Read-Host "Press Enter to close" }
    exit 1
}

# اگر برنامه باز است، بسته شود تا فایل‌ها قابل بازنویسی باشند
Get-Process -Name 'AmirHesab' -ErrorAction SilentlyContinue | ForEach-Object {
    try { $_.Kill() } catch { }
}
Start-Sleep -Milliseconds 400

if ($IsUpdate) {
    Write-Step "Current version: $OldVersion  ->  New version: $Version"
    Write-Step 'Backing up your data (before replacing the program files)'
    $snapshot = Backup-DataBeforeUpdate
    if ($snapshot) {
        Write-Host "   Data backup: $snapshot" -ForegroundColor Yellow
    } else {
        Write-Host "   (No data found to back up; nothing has been recorded yet.)" -ForegroundColor Yellow
    }
}

Write-Step "Copying program files to: $Target"
if (-not (Test-Path $Target)) { New-Item -ItemType Directory -Path $Target | Out-Null }
Copy-Item -Path (Join-Path $Source '*') -Destination $Target -Recurse -Force
Copy-Item -Path (Join-Path $PSScriptRoot 'uninstall.ps1') -Destination $Target -Force
# ابزار بازنشانی رمز هم کنار برنامه نصب می‌شود تا هر وقت لازم شد در دسترس باشد
foreach ($extra in @('reset_pin.ps1', 'بازنشانی-رمز.cmd')) {
    $source = Join-Path $PSScriptRoot $extra
    if (Test-Path $source) { Copy-Item $source $Target -Force }
}

$exePath = Join-Path $Target 'AmirHesab.exe'

Write-Step 'Creating the Start-menu shortcut'
$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$okStart = New-Shortcut -Folder $startMenu -TargetPath $exePath -WorkingDir $Target `
    -IconPath $exePath -Description $AppName

Write-Step 'Creating the desktop shortcut'
$desktop = [Environment]::GetFolderPath('Desktop')
$okDesktop = New-Shortcut -Folder $desktop -TargetPath $exePath -WorkingDir $Target `
    -IconPath $exePath -Description $AppName

Write-Step 'Registering the app in Windows "Apps & features"'
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$Slug"
if (-not (Test-Path $uninstallKey)) { New-Item -Path $uninstallKey -Force | Out-Null }
Set-ItemProperty -Path $uninstallKey -Name 'DisplayName' -Value $AppName
Set-ItemProperty -Path $uninstallKey -Name 'DisplayVersion' -Value $Version
Set-ItemProperty -Path $uninstallKey -Name 'Publisher' -Value 'امیر'
Set-ItemProperty -Path $uninstallKey -Name 'InstallLocation' -Value $Target
Set-ItemProperty -Path $uninstallKey -Name 'DisplayIcon' -Value $exePath
Set-ItemProperty -Path $uninstallKey -Name 'UninstallString' `
    -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Target\uninstall.ps1`""
Set-ItemProperty -Path $uninstallKey -Name 'NoModify' -Value 1 -Type DWord
Set-ItemProperty -Path $uninstallKey -Name 'NoRepair' -Value 1 -Type DWord
Set-ItemProperty -Path $uninstallKey -Name 'EstimatedSize' -Value 32000 -Type DWord

Write-Host ""
if ($IsUpdate) {
    Write-Host "   [OK] Update finished successfully." -ForegroundColor Green
} else {
    Write-Host "   [OK] Installation finished successfully." -ForegroundColor Green
}
if ($okDesktop -or $okStart) {
    Write-Host "   Shortcut created on the Desktop and in the Start menu." -ForegroundColor Green
} else {
    Write-Host "   The shortcut could not be created, but the app is installed. Run:" -ForegroundColor Yellow
    Write-Host "   $exePath" -ForegroundColor Yellow
}
Write-Host ""
Write-Host "   Your shop data is stored in this folder:" -ForegroundColor Yellow
Write-Host "   $DataDir" -ForegroundColor Yellow
if ($IsUpdate) {
    Write-Host "   That folder was left untouched; only the program files were replaced." -ForegroundColor Yellow
    Write-Host "   On first launch the app upgrades the data structure if needed" -ForegroundColor Yellow
    Write-Host "   and takes a backup first." -ForegroundColor Yellow
}
Write-Host ""
if (-not $Silent) {
    $answer = Read-Host 'Start the app now? (yes / no)'
    Write-Host ''
    if ($answer -match '^(y|Y|yes|YES|ب|بله|آری)') {
        Start-Process $exePath
        Write-Host "The app was started." -ForegroundColor Green
    }
}
exit 0

# ساخت بستهٔ توزیع برنامهٔ حسابداری و انبارداری امیر
# اجرا:  powershell -ExecutionPolicy Bypass -File build\make_release.ps1
#
# کارهایی که انجام می‌دهد:
#   ۱) خواندن شمارهٔ نسخه از amirhesab\__init__.py (تنها جای تغییر نسخه)
#   ۲) ساخت آیکون   ۳) تست‌های منطق   ۴) آزمون رابط کاربری از سورس
#   ۵) ساخت exe با PyInstaller   ۶) آزمون exe ساخته‌شده
#   ۷) چیدن پوشهٔ نصب (با نسخهٔ درست در نصب‌کننده)   ۸) فشرده‌سازی zip
#
# روی سرور ساخت بدون محیط گرافیکی: -SkipGuiSelftest را بدهید تا جای آزمون
# رابط کاربری، آزمون منطق (--selftest-core) اجرا شود.
#
# برای انتشار نسخهٔ بعدی فقط VERSION را در amirhesab\__init__.py عوض کنید؛
# بقیهٔ جاها خودکار به‌روز می‌شود. راهنمای کامل به‌روزرسانی: docs\UPDATE.md

param(
    # روی سرور ساخت (GitHub Actions) که پنجرهٔ گرافیکی وجود ندارد،
    # آزمون‌های رابط کاربری با آزمون منطق (--selftest-core) جایگزین می‌شوند.
    [switch]$SkipGuiSelftest
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# اگر محیط مجازی هست از آن استفاده کن، وگرنه پایتون نصب‌شده روی سیستم
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    $found = Get-Command python -ErrorAction SilentlyContinue
    if (-not $found) {
        Write-Host 'پایتون پیدا نشد. اول این را اجرا کنید:' -ForegroundColor Red
        Write-Host '   python -m venv .venv' -ForegroundColor Yellow
        Write-Host '   .venv\Scripts\python.exe -m pip install pyinstaller pillow' -ForegroundColor Yellow
        exit 1
    }
    $python = $found.Source
}
Write-Host "   پایتون: $python" -ForegroundColor DarkGray

function Copy-Utf8Bom($src, $dst) {
    $text = Get-Content -Raw -Encoding UTF8 $src
    [System.IO.File]::WriteAllText($dst, $text, (New-Object System.Text.UTF8Encoding($true)))
}

function Fail($message) {
    Write-Host $message -ForegroundColor Red
    exit 1
}

Write-Host '۱/۸ خواندن شمارهٔ نسخه...' -ForegroundColor Cyan
$initText = Get-Content -Raw -Encoding UTF8 (Join-Path $root 'amirhesab\__init__.py')
if ($initText -notmatch 'VERSION\s*=\s*.([0-9]+\.[0-9]+\.[0-9]+).') {
    Fail 'شمارهٔ نسخه در amirhesab\__init__.py پیدا نشد.'
}
$version = $Matches[1]
Write-Host "   نسخهٔ این انتشار: $version" -ForegroundColor Green

Write-Host '۲/۸ ساخت آیکون و لوگو...' -ForegroundColor Cyan
& $python tools\make_icon.py
& $python tools\make_logo.py

Write-Host '۳/۸ تست‌های منطق و مهاجرت...' -ForegroundColor Cyan
& $python -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { Fail 'تست‌ها رد شدند؛ ساخت متوقف شد.' }

if ($SkipGuiSelftest) {
    Write-Host '۴/۸ آزمون منطق و صفحه‌های Qt از سورس (بدون نیاز به نمایشگر)...' -ForegroundColor Cyan
    & $python main.py --selftest-core
    if ($LASTEXITCODE -ne 0) { Fail 'آزمون منطق رد شد؛ ساخت متوقف شد.' }
    $env:QT_QPA_PLATFORM = 'offscreen'
    & $python main.py --selftest-qt
    if ($LASTEXITCODE -ne 0) { Fail 'آزمون صفحه‌های Qt رد شد؛ ساخت متوقف شد.' }
} else {
    Write-Host '۴/۸ آزمون رابط کاربری از سورس...' -ForegroundColor Cyan
    & $python main.py --selftest
    if ($LASTEXITCODE -ne 0) { Fail 'آزمون رابط کاربری رد شد؛ ساخت متوقف شد.' }
}

# نشانهٔ ساخت نسخهٔ آزمایشی اگر از اجرای ناموفق قبلی مانده باشد، پاک می‌شود؛
# وگرنه بستهٔ اصلی هم دمو ساخته می‌شد.
$editionMarker = Join-Path $root 'amirhesab\core\_edition_build.py'
if (Test-Path $editionMarker) { Remove-Item $editionMarker -Force }

Write-Host '۵/۸ ساخت فایل اجرایی (exe)...' -ForegroundColor Cyan
& $python -m PyInstaller --noconfirm --clean --distpath dist --workpath build\work build\AmirHesab.spec
if ($LASTEXITCODE -ne 0) { Fail 'ساخت exe ناموفق بود.' }

$exe = Join-Path $root 'dist\AmirHesab\AmirHesab.exe'

if ($SkipGuiSelftest) {
    Write-Host '۶/۸ آزمون نسخهٔ ساخته‌شده (نسخه + بررسی منطق بدون رابط گرافیکی)...' `
        -ForegroundColor Cyan
    $selftestArg = '--selftest-core'
} else {
    Write-Host '۶/۸ آزمون نسخهٔ ساخته‌شده (نسخه + همهٔ بررسی‌های رابط کاربری)...' `
        -ForegroundColor Cyan
    $selftestArg = '--selftest'
}
$versionReport = Join-Path $root 'dist\exe-version.txt'
$reportPath = Join-Path $root 'dist\selftest-report.txt'
Remove-Item $versionReport, $reportPath -ErrorAction SilentlyContinue
$env:AMIRHESAB_OUTPUT_FILE = $versionReport
$versionProcess = Start-Process -FilePath $exe -ArgumentList '--version' -Wait -PassThru `
    -WindowStyle Hidden
if ($versionProcess.ExitCode -ne 0) { Fail 'اجرای exe برای خواندن نسخه ناموفق بود.' }
if (-not (Select-String -Path $versionReport -SimpleMatch $version -Quiet)) {
    Fail "نسخهٔ گزارش‌شده توسط exe با $version نمی‌خواند؛ فایل: dist\exe-version.txt"
}
$env:AMIRHESAB_SELFTEST_REPORT = $reportPath
$process = Start-Process -FilePath $exe -ArgumentList $selftestArg -Wait -PassThru `
    -WindowStyle Hidden
if ($process.ExitCode -ne 0) {
    Fail "آزمون خودکار نسخهٔ بسته‌بندی‌شده رد شد (کد $($process.ExitCode)). گزارش: $reportPath"
}
if (-not (Test-Path $reportPath)) { Fail "گزارش آزمون ساخته نشد: $reportPath" }
$reportText = Get-Content -Raw -Encoding UTF8 $reportPath
if ($reportText -match '\[FAIL\]') { Fail "در گزارش آزمون، بررسی ناموفق وجود دارد: $reportPath" }
$passed = ([regex]::Matches($reportText, '\[OK\]')).Count
Write-Host "   آزمون نسخهٔ بسته‌بندی‌شده پاس شد ($passed بررسی)." -ForegroundColor Green

Write-Host '۷/۸ چیدن پوشهٔ نصب...' -ForegroundColor Cyan
$release = Join-Path $root "dist\AmirHesab-Setup-$version"
if (Test-Path $release) { Remove-Item $release -Recurse -Force }
New-Item -ItemType Directory -Path (Join-Path $release 'app') | Out-Null
Copy-Item -Path (Join-Path $root 'dist\AmirHesab\*') -Destination (Join-Path $release 'app') -Recurse -Force
Copy-Utf8Bom (Join-Path $root 'installer\uninstall.ps1') (Join-Path $release 'uninstall.ps1')
Copy-Utf8Bom (Join-Path $root 'installer\reset_pin.ps1') (Join-Path $release 'reset_pin.ps1')
Copy-Utf8Bom (Join-Path $root 'installer\README-نصب.txt') (Join-Path $release 'README-نصب.txt')
Copy-Item (Join-Path $root 'installer\INSTALL.txt') $release -Force
Copy-Item (Join-Path $root 'installer\install.cmd') $release -Force
Copy-Item (Join-Path $root 'installer\uninstall.cmd') $release -Force
Copy-Item (Join-Path $root 'installer\بازنشانی-رمز.cmd') $release -Force

# ابزارهای ساخت لایسنس و فایل‌های توسعهٔ فروشنده هرگز نباید در بستهٔ نصب باشند.
foreach ($name in @('make-license.cmd', 'tools', 'tests', 'docs', 'build',
                     'license-private-key.json')) {
    if (Test-Path (Join-Path $release $name)) {
        Fail "فایل توسعه در بستهٔ نصب پیدا شد: $name"
    }
    if (Test-Path (Join-Path $release "app\$name")) {
        Fail "فایل توسعه در پوشهٔ app بستهٔ نصب پیدا شد: $name"
    }
}

# نصب‌کننده با شمارهٔ نسخهٔ همین انتشار نوشته می‌شود تا در «برنامه‌ها و ویژگی‌ها»
# و پیام‌های نصب/به‌روزرسانی، نسخهٔ درست نمایش داده شود.
$installer = Get-Content -Raw -Encoding UTF8 (Join-Path $root 'installer\install.ps1')
$installer = [regex]::Replace($installer, "\`$Version = '[0-9]+\.[0-9]+\.[0-9]+'",
                              "`$Version = '$version'")
[System.IO.File]::WriteAllText((Join-Path $release 'install.ps1'), $installer,
                               (New-Object System.Text.UTF8Encoding($true)))

Write-Host '۸/۸ فشرده‌سازی بستهٔ نصب...' -ForegroundColor Cyan
$zip = Join-Path $root "dist\AmirHesab-Setup-$version-win-x64.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $release '*') -DestinationPath $zip -Force

$size = [math]::Round((Get-Item $zip).Length / 1MB, 1)
Write-Host ''
Write-Host "✅ بستهٔ نصب نسخهٔ $version آماده شد: $zip ($size مگابایت)" -ForegroundColor Green
Write-Host '   نصب اول: پوشهٔ فشرده را باز کنید و روی install.cmd دوبار کلیک کنید.' -ForegroundColor Green
Write-Host '   به‌روزرسانی نسخهٔ قبلی: همان install.cmd را اجرا کنید؛ اطلاعات حفظ می‌شود.' -ForegroundColor Green

# ---------------------------------------------------------------- نسخهٔ دمو
# همان کد، با یک نشانهٔ ساخت داخل exe (``_edition_build.py``) که فقط برای
# همین بیلد نوشته می‌شود و بلافاصله پاک می‌گردد. پس پاک‌کردن فایل‌های کنار
# برنامه، نسخهٔ آزمایشی را به نسخهٔ اصلی تبدیل نمی‌کند.
Write-Host ''
Write-Host 'ساخت بستهٔ نسخهٔ آزمایشی (۷ روز)...' -ForegroundColor Cyan
try {
    [System.IO.File]::WriteAllText($editionMarker,
        "# -*- coding: utf-8 -*-`n# نشانهٔ ساخت نسخهٔ آزمایشی - خودکار تولید می‌شود`nEDITION = 'demo'`nTRIAL_DAYS = 7`n",
        (New-Object System.Text.UTF8Encoding($false)))
    & $python -m PyInstaller --noconfirm --clean --distpath dist --workpath build\work build\AmirHesab.spec
    if ($LASTEXITCODE -ne 0) { Fail 'ساخت exe نسخهٔ آزمایشی ناموفق بود.' }
} finally {
    if (Test-Path $editionMarker) { Remove-Item $editionMarker -Force }
}

$demoRelease = Join-Path $root "dist\AmirHesab-Demo-Setup-$version"
if (Test-Path $demoRelease) { Remove-Item $demoRelease -Recurse -Force }
New-Item -ItemType Directory -Path (Join-Path $demoRelease 'app') | Out-Null
Copy-Item -Path (Join-Path $root 'dist\AmirHesab\*') -Destination (Join-Path $demoRelease 'app') -Recurse -Force
Copy-Utf8Bom (Join-Path $root 'installer\reset_pin.ps1') (Join-Path $demoRelease 'reset_pin.ps1')
Copy-Utf8Bom (Join-Path $root 'installer\README-دمو.txt') (Join-Path $demoRelease 'README-دمو.txt')
Copy-Item (Join-Path $root 'installer\INSTALL.txt') $demoRelease -Force
Copy-Item (Join-Path $root 'installer\install.cmd') $demoRelease -Force
Copy-Item (Join-Path $root 'installer\uninstall.cmd') $demoRelease -Force
Copy-Item (Join-Path $root 'installer\بازنشانی-رمز.cmd') $demoRelease -Force

# نصب‌کننده و حذف‌کنندهٔ همین بسته «دمو» و با شمارهٔ نسخهٔ همین انتشار نوشته می‌شوند.
$installerText = Get-Content -Raw -Encoding UTF8 (Join-Path $root 'installer\install.ps1')
$installerText = [regex]::Replace($installerText, "\`$Version = '[0-9]+\.[0-9]+\.[0-9]+'", "`$Version = '$version'")
$installerText = [regex]::Replace($installerText, "\`$Edition = 'full'", "`$Edition = 'demo'")
[System.IO.File]::WriteAllText((Join-Path $demoRelease 'install.ps1'), $installerText,
                               (New-Object System.Text.UTF8Encoding($true)))
$uninstallerText = Get-Content -Raw -Encoding UTF8 (Join-Path $root 'installer\uninstall.ps1')
$uninstallerText = [regex]::Replace($uninstallerText, "\`$Edition = 'full'", "`$Edition = 'demo'")
[System.IO.File]::WriteAllText((Join-Path $demoRelease 'uninstall.ps1'), $uninstallerText,
                               (New-Object System.Text.UTF8Encoding($true)))

$demoZip = Join-Path $root "dist\AmirHesab-Demo-Setup-$version-win-x64.zip"
if (Test-Path $demoZip) { Remove-Item $demoZip -Force }
Compress-Archive -Path (Join-Path $demoRelease '*') -DestinationPath $demoZip -Force
$demoSize = [math]::Round((Get-Item $demoZip).Length / 1MB, 1)
Write-Host "✅ بستهٔ نسخهٔ آزمایشی آماده شد: $demoZip ($demoSize مگابایت)" -ForegroundColor Green
Write-Host '   نصب دمو بدون کد لایسنس است و مهلتش از اولین اجرا ۷ روز می‌شود.' -ForegroundColor Green

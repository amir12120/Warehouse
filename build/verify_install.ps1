# بررسی نسخهٔ نصب‌شده — برای چک‌لیست انتشار و به‌روزرسانی
# اجرا:  powershell -ExecutionPolicy Bypass -File build\verify_install.ps1
#
# چه چیزی را چک می‌کند؟
#   ۱) فایل اجرایی و نسخهٔ نصب‌شده
#   ۲) میانبر دسکتاپ و منوی شروع (با خواندن مستقیم فایل میانبر؛ خواندن با COM روی
#      ویندوزهایی که زبانشان فارسی نیست برای نام‌های فارسی خطا می‌دهد)
#   ۳) ثبت در «برنامه‌ها و ویژگی‌ها» و دکمهٔ حذف
#   ۴) وجود فایل اطلاعات کاربر
#   ۵) اجرای آزمون خودکار نسخهٔ نصب‌شده و شمارش بررسی‌های موفق
#
# خروجی: کد ۰ اگر همه‌چیز درست باشد، ۱ اگر چیزی ایراد داشته باشد.

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$Slug = 'AmirHesab'
$App = Join-Path $env:LOCALAPPDATA "Programs\$Slug\AmirHesab.exe"
$results = @()

function Check($name, $ok, $detail = '') {
    $script:results += [pscustomobject]@{ name = $name; ok = [bool]$ok; detail = "$detail" }
}

# فایل میانبر (.lnk) مسیر هدف را به‌صورت متن ذخیره می‌کند؛ خواندن خام فایل
# مستقل از زبان سیستم کار می‌کند.
function ShortcutTargets($folder) {
    $targets = @()
    Get-ChildItem $folder -Filter '*.lnk' -ErrorAction SilentlyContinue | ForEach-Object {
        $bytes = [System.IO.File]::ReadAllBytes($_.FullName)
        $text = [System.Text.Encoding]::Unicode.GetString($bytes) + `
                [System.Text.Encoding]::GetEncoding(1252).GetString($bytes)
        if ($text -match 'AmirHesab\.exe') { $targets += $_.FullName }
    }
    return $targets
}

Check "installed exe exists ($App)" (Test-Path $App)

$desktop = [Environment]::GetFolderPath('Desktop')
$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
Check 'desktop shortcut targets the app' (@(ShortcutTargets $desktop).Count -ge 1)
Check 'start menu shortcut targets the app' (@(ShortcutTargets $startMenu).Count -ge 1)

$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$Slug"
$props = Get-ItemProperty $key -ErrorAction SilentlyContinue
Check 'registered in Programs and Features' ($null -ne $props)
if ($props) {
    Check 'registered version looks valid' `
        ($props.DisplayVersion -match '^[0-9]+\.[0-9]+\.[0-9]+$') $props.DisplayVersion
    Check 'install location recorded' ($props.InstallLocation -eq (Split-Path $App)) `
        $props.InstallLocation
    Check 'uninstall command present' ($props.UninstallString -match 'uninstall\.ps1')
    Check 'NoModify and NoRepair set' ($props.NoModify -eq 1 -and $props.NoRepair -eq 1)
}

$dataDir = Join-Path $env:LOCALAPPDATA $Slug
$db = Join-Path $dataDir 'amirhesab.db'
Check "user data file exists ($db)" (Test-Path $db)
Check 'data folder is outside the app folder' (-not $db.StartsWith((Split-Path $App)))

$report = Join-Path $env:TEMP 'amirhesab-installed-selftest.txt'
Remove-Item $report -ErrorAction SilentlyContinue
$env:AMIRHESAB_SELFTEST_REPORT = $report
$proc = Start-Process -FilePath $App -ArgumentList '--selftest' -Wait -PassThru -WindowStyle Hidden
Check 'selftest exit code is 0' ($proc.ExitCode -eq 0) "exit=$($proc.ExitCode)"
if (Test-Path $report) {
    $text = Get-Content -Raw -Encoding UTF8 $report
    $okCount = ([regex]::Matches($text, '\[OK\]')).Count
    $failCount = ([regex]::Matches($text, '\[FAIL\]')).Count
    Check 'no failed check in selftest report' ($failCount -eq 0) "failed=$failCount"
    Check 'all selftest checks passed' ($okCount -ge 20) "ok=$okCount"
} else {
    Check 'selftest report written' $false $report
}

Write-Host ''
$results | ForEach-Object {
    $mark = if ($_.ok) { 'OK  ' } else { 'FAIL' }
    Write-Host "$mark  $($_.name)  $($_.detail)"
}
$failed = @($results | Where-Object { -not $_.ok })
Write-Host ''
if ($failed.Count -eq 0) {
    Write-Host 'RESULT: installed build verified.' -ForegroundColor Green
    exit 0
}
Write-Host "RESULT: $($failed.Count) check(s) failed." -ForegroundColor Red
exit 1

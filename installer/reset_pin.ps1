# بازنشانی رمز ورود برنامه حسابداری و انبارداری امیر
# اجرا:  روی فایل «بازنشانی-رمز.cmd» دوبار کلیک کنید
#
# این اسکریپت فقط «رمز ورود» را پاک می‌کند؛ کالاها، فاکتورها، خدمات، هزینه‌ها و
# پشتیبان‌ها هیچ تغییری نمی‌کنند.

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$installed = Join-Path $env:LOCALAPPDATA 'Programs\AmirHesab\AmirHesab.exe'
$portable = Join-Path $PSScriptRoot 'app\AmirHesab.exe'
$exe = $null
if (Test-Path $installed) { $exe = $installed }
elseif (Test-Path $portable) { $exe = $portable }

Write-Host ''
Write-Host '  Reset the login PIN - Amir Warehouse & Accounting' -ForegroundColor Cyan
Write-Host '  ------------------------------------------------' -ForegroundColor DarkGray

if (-not $exe) {
    Write-Host '  The app was not found on this computer.' -ForegroundColor Red
    Write-Host '  Install the app first, then run this file again.' -ForegroundColor Yellow
    exit 1
}

$answer = Read-Host '  Remove the login PIN? (yes / no)'
if ($answer -notmatch '^(b|B|y|Y|ب|بله|آری|a|A)') {
    Write-Host '  Nothing was changed.' -ForegroundColor DarkGray
    exit 0
}

$out = Join-Path $env:TEMP 'amirhesab-reset-pin.txt'
Remove-Item $out -ErrorAction SilentlyContinue
$env:AMIRHESAB_OUTPUT_FILE = $out
$process = Start-Process -FilePath $exe -ArgumentList '--reset-pin' -Wait -PassThru `
    -WindowStyle Hidden
if (Test-Path $out) {
    Get-Content -Raw -Encoding UTF8 $out | Write-Host
} else {
    Write-Host "  Exit code: $($process.ExitCode)" -ForegroundColor Yellow
}
Write-Host '  Now open the app; it starts without a PIN.' -ForegroundColor Green
Write-Host '  (Your shop data is unchanged.)' -ForegroundColor Green
Write-Host ''

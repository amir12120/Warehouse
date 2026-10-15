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
Write-Host '  بازنشانی رمز ورود برنامه حسابداری و انبارداری امیر' -ForegroundColor Cyan
Write-Host '  ------------------------------------------------' -ForegroundColor DarkGray

if (-not $exe) {
    Write-Host '  برنامه روی این رایانه پیدا نشد.' -ForegroundColor Red
    Write-Host '  اول برنامه را نصب کنید، بعد این فایل را اجرا کنید.' -ForegroundColor Yellow
    exit 1
}

$answer = Read-Host '  رمز ورود پاک شود؟ (بله / خیر)'
if ($answer -notmatch '^(b|B|y|Y|ب|بله|آری|a|A)') {
    Write-Host '  کاری انجام نشد.' -ForegroundColor DarkGray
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
    Write-Host "  نتیجهٔ اجرا: کد $($process.ExitCode)" -ForegroundColor Yellow
}
Write-Host '  حالا برنامه را باز کنید؛ بدون رمز وارد می‌شود.' -ForegroundColor Green
Write-Host '  (اطلاعات فروشگاه دست‌نخورده باقی مانده است.)' -ForegroundColor Green
Write-Host ''

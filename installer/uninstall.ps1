# حذف برنامهٔ حسابداری و انبارداری امیر
# اطلاعات فروشگاه به‌صورت پیش‌فرض پاک نمی‌شود تا اشتباهی از دست نرود.

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$AppName = 'برنامه حسابداری و انبارداری امیر'
$Slug = 'AmirHesab'
$Target = Join-Path $env:LOCALAPPDATA "Programs\$Slug"
$DataDir = Join-Path $env:LOCALAPPDATA $Slug
$ShortcutNames = @('حسابداری و انبارداری امیر', 'AmirHesab')

Write-Host ""
Write-Host "=== حذف $AppName ===" -ForegroundColor Yellow
Write-Host ""

Get-Process -Name 'AmirHesab' -ErrorAction SilentlyContinue | ForEach-Object {
    try { $_.Kill() } catch { }
}
Start-Sleep -Milliseconds 400

Write-Host "   حذف میانبرها..." -ForegroundColor Cyan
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

Write-Host "   حذف ثبت برنامه در ویندوز..." -ForegroundColor Cyan
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$Slug"
if (Test-Path $uninstallKey) { Remove-Item $uninstallKey -Recurse -Force }

Write-Host ""
Write-Host "   اطلاعات فروشگاه (کالاها، فاکتورها، سودها و پشتیبان‌ها) اینجا است:" -ForegroundColor Yellow
Write-Host "   $DataDir" -ForegroundColor Yellow
$answer = Read-Host 'این اطلاعات هم پاک شود؟ (خیر = نگه‌داری برای نصب بعدی) [بله/خیر]'
if ($answer -match '^(b|B|y|Y|ب|بله|آری)') {
    if (Test-Path $DataDir) {
        Remove-Item $DataDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "   اطلاعات پاک شد." -ForegroundColor Red
    }
} else {
    Write-Host "   اطلاعات نگه داشته شد. (پیشنهاد: از پوشه یک نسخهٔ پشتیبان بگیرید)" -ForegroundColor Green
}

Write-Host "   حذف فایل‌های برنامه..." -ForegroundColor Cyan
if (Test-Path $Target) {
    # پوشه چند لحظه بعد پاک می‌شود تا خود فایل حذف هم پاک شود
    Start-Process -FilePath 'cmd.exe' `
        -ArgumentList "/c timeout /t 2 /nobreak >nul & rd /s /q `"$Target`"" `
        -WindowStyle Hidden
}

Write-Host ""
Write-Host "   ✅ برنامه حذف شد." -ForegroundColor Green
Start-Sleep -Seconds 1

# بازسازی میانبر دسکتاپ و منوی شروع با آیکون تازه
#
# چرا این‌طور نوشته شده: COM (WScript.Shell) وقتی مسیر نام فارسی دارد و
# PowerShell از یک میزبان با کدپیج غیرفارسی اجرا می‌شود، مسیر را نمی‌خواند و
# TargetPath خالی برمی‌گردد. راه‌حل همان کاری است که install.ps1 می‌کند:
# میانبر با نام موقت انگلیسی ساخته می‌شود و بعد با File.Move (که یونیکد را
# درست می‌فهمد) به نام فارسی نهایی منتقل می‌شود.
$ErrorActionPreference = 'Stop'

$exe     = Join-Path $env:LOCALAPPDATA 'Programs\AmirHesab\AmirHesab.exe'
$workDir = Join-Path $env:LOCALAPPDATA 'Programs\AmirHesab'
$icon    = Join-Path $workDir 'AmirHesab.ico'

Write-Output "exe : $(Test-Path -LiteralPath $exe)"
Write-Output "ico : $(Test-Path -LiteralPath $icon)"

$shell = New-Object -ComObject WScript.Shell

function New-IconShortcut($folder, $finalName) {
    if (-not (Test-Path -LiteralPath $folder)) { return $false }
    $temp = Join-Path $folder 'AmirHesabTmp.lnk'
    $final = Join-Path $folder $finalName
    $link = $shell.CreateShortcut($temp)
    $link.TargetPath       = $exe
    $link.WorkingDirectory = $workDir
    $link.IconLocation     = "$icon,0"
    $link.Description      = 'Amir Hesab (Warehouse & Accounting)'
    $link.Save()
    if (Test-Path -LiteralPath $final) { Remove-Item -LiteralPath $final -Force }
    [System.IO.File]::Move($temp, $final)
    return (Test-Path -LiteralPath $final)
}

# نام فارسی میانبر از خود فایل‌سیستم خوانده می‌شود
$desktop = [Environment]::GetFolderPath('Desktop')
$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'

$desktopName = $null
foreach ($f in Get-ChildItem -LiteralPath $desktop -Filter '*.lnk' -ErrorAction SilentlyContinue) {
    if ($f.Name -like '*AmirHesab*' -or $f.Name -match '\u0627\u0646\u0628\u0627\u0631\u062F\u0627\u0631\u06CC') {
        $desktopName = $f.Name
    }
}
if (-not $desktopName) {
    # اگر پیدا نشد، همان نامی که نصب‌کننده می‌سازد
    $desktopName = (Get-ChildItem -LiteralPath $desktop -Filter '*.lnk' |
        Where-Object { $_.Name -notmatch '^[A-Za-z]' } |
        Select-Object -First 1).Name
}
Write-Output "desktop shortcut name: $desktopName"

if ($desktopName) {
    $ok = New-IconShortcut $desktop $desktopName
    Write-Output "desktop rebuilt: $ok"
    $ok2 = New-IconShortcut $startMenu $desktopName
    Write-Output "start menu rebuilt: $ok2"
}

# اثبات: آیکون میانبر را از فایل .lnk بخوانیم
$probe = Join-Path $desktop $desktopName
if (Test-Path -LiteralPath $probe) {
    $bytes = [System.IO.File]::ReadAllBytes($probe)
    $text = [System.Text.Encoding]::Unicode.GetString($bytes)
    if ($text -match 'AmirHesab\.ico') { Write-Output 'PROOF: shortcut references AmirHesab.ico' }
    if ($text -match 'AmirHesab\.exe') { Write-Output 'PROOF: shortcut targets AmirHesab.exe' }
}
Write-Output 'done'

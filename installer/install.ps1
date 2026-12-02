# نصب برنامهٔ حسابداری و انبارداری امیر
# این اسکریپت نیازی به دسترسی مدیر ندارد: برنامه در پوشهٔ کاربر نصب می‌شود.
#
# -Silent : برای به‌روزرسانی از داخل برنامه. هیچ سؤالی نمی‌پرسد، برنامه را
#           خودکار اجرا نمی‌کند و در پایان کد خروج ۰ (موفق) یا ۱ (ناموفق) می‌دهد.
#           به‌روزرسان پس از پایان، خودش برنامه را دوباره باز می‌کند.
# -LicenseKey KEY : کد لایسنس برای نصب بدون پرسش (اختیاری؛ در حالت -Silent
#                  اگر داده شود بررسی و ثبت می‌شود).
param([switch]$Silent, [string]$LicenseKey = '')

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$AppName = 'برنامه حسابداری و انبارداری امیر'
# نام انگلیسی فقط برای پیام‌های کنسول؛ پنجرهٔ cmd فارسی را درست نشان نمی‌دهد.
$AppNameConsole = 'Amir Hesab (Warehouse & Accounting)'
$Slug = 'AmirHesab'
$Version = '1.6.0'
# نسخه: 'full' نسخهٔ اصلی، 'demo' نسخهٔ آزمایشی. اسکریپت ساخت برای بستهٔ دمو
# همین خط را به 'demo' عوض می‌کند.
$Edition = 'full'
$TrialDays = 7
$Source = Join-Path $PSScriptRoot 'app'
$Target = Join-Path $env:LOCALAPPDATA "Programs\$Slug"
$DataDir = Join-Path $env:LOCALAPPDATA $Slug
$ShortcutName = 'حسابداری و انبارداری امیر'   # نام میانبری که کاربر می‌بیند
$ShortcutAscii = 'AmirHesab'

function Write-Step($text) { Write-Host "   $text" -ForegroundColor Cyan }

# ---------------------------------------------------------------- prerequisites
# پیش‌نیازهای واقعی برنامه در هر ویندوز تازه، پیش از هر تغییری بررسی می‌شوند:
#   ۱) ویندوز ۱۰/۱۱ ۶۴بیتی (ساخت ۱۷۷۶۳ یا بالاتر)
#   ۲) Windows PowerShell 5 یا جدیدتر
#   ۳) فضای خالی کافی روی درایو ویندوز
#   ۴) Microsoft Visual C++ 2015-2022 Runtime (x64) — Qt 6 برای msvcp140.dll به آن
#      نیاز دارد و در ویندوز تازه نصب نیست.
# اگر Runtime نصب نباشد، آخرین نسخهٔ رسمی مایکروسافت دانلود و بی‌صدا نصب می‌شود
# (ویندوز ممکن است برای همین یک مورد تأیید مدیر را بپرسد). پیام‌ها انگلیسی‌اند تا
# در پنجرهٔ cmd ویندوزهای غیرفارسی هم خوانا باشند.
$MinWindowsBuild = 17763
$VCRedistUrl = 'https://aka.ms/vs/17/release/vc_redist.x64.exe'

function Test-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-VCRuntime {
    # کلید رسمی redist در رجیستری؛ اگر Installed=1 باشد، Runtime کامل است.
    foreach ($key in @('HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64',
                       'HKLM:\SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x64')) {
        if (Test-Path $key) {
            $installed = (Get-ItemProperty -Path $key -Name 'Installed' `
                -ErrorAction SilentlyContinue).Installed
            if ($installed -eq 1) { return $true }
        }
    }
    # اگر رجیستری در دسترس نبود، وجود خودِ DLLها ملاک است.
    foreach ($dll in @('msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll')) {
        if (-not (Test-Path (Join-Path $env:WINDIR "System32\$dll"))) { return $false }
    }
    return $true
}

function Install-VCRuntime {
    $setup = Join-Path $env:TEMP 'vc_redist.x64.exe'
    Remove-Item $setup -Force -ErrorAction SilentlyContinue
    Write-Step 'Microsoft Visual C++ 2015-2022 Runtime is missing; downloading the latest version...'
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $VCRedistUrl -OutFile $setup -UseBasicParsing -TimeoutSec 300
    } catch {
        Write-Host "   Download failed: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host '   Check the internet connection and run install.cmd again,' -ForegroundColor Yellow
        Write-Host "   or install the runtime manually from: $VCRedistUrl" -ForegroundColor Yellow
        return $false
    }
    if (-not (Test-Path $setup) -or (Get-Item $setup).Length -lt 10MB) {
        Write-Host '   The downloaded installer is incomplete (network problem?).' -ForegroundColor Red
        return $false
    }
    Write-Step 'Installing the runtime (Windows may ask for administrator approval)...'
    $installArgs = @('/install', '/quiet', '/norestart')
    $okCodes = @(0, 1638, 3010)   # 1638 = a newer version is already installed
    $code = $null
    try {
        if (Test-Administrator) {
            $proc = Start-Process -FilePath $setup -ArgumentList $installArgs -Wait -PassThru
        } else {
            $proc = Start-Process -FilePath $setup -ArgumentList $installArgs -Verb RunAs -Wait -PassThru
        }
        $code = $proc.ExitCode
    } catch {
        Write-Host "   The runtime installer could not run: $($_.Exception.Message)" -ForegroundColor Red
    }
    if ($null -ne $code -and $okCodes -notcontains $code) {
        Write-Host "   The runtime installer returned code $code." -ForegroundColor Yellow
    }
    Start-Sleep -Seconds 1
    if (-not (Test-VCRuntime)) {
        Write-Host '   The Visual C++ runtime is still missing.' -ForegroundColor Red
        Write-Host "   Install it manually from $VCRedistUrl and run install.cmd again." -ForegroundColor Yellow
        return $false
    }
    return $true
}

function Test-Prerequisites {
    Write-Step 'Checking prerequisites...'
    $ok = $true

    if ([Environment]::Is64BitOperatingSystem) {
        Write-Host '   [OK] 64-bit Windows' -ForegroundColor Green
    } else {
        Write-Host '   [X]  This app needs 64-bit Windows 10 or 11.' -ForegroundColor Red
        $ok = $false
    }

    $build = [Environment]::OSVersion.Version.Build
    if ($build -ge $MinWindowsBuild) {
        Write-Host "   [OK] Windows 10/11 (build $build)" -ForegroundColor Green
    } elseif ($build -gt 0) {
        Write-Host "   [X]  Windows build $build is too old; Windows 10 (1809) or newer is required." -ForegroundColor Red
        $ok = $false
    }

    if ($PSVersionTable.PSVersion.Major -ge 5) {
        Write-Host '   [OK] Windows PowerShell 5 or newer' -ForegroundColor Green
    } else {
        Write-Host '   [X]  Windows PowerShell 5 or newer is required.' -ForegroundColor Red
        $ok = $false
    }

    try {
        $drive = Get-PSDrive -Name $env:SystemDrive.TrimEnd(':') -ErrorAction Stop
        $freeMb = [math]::Round($drive.Free / 1MB)
        if ($freeMb -ge 500) {
            Write-Host "   [OK] Free disk space: $freeMb MB" -ForegroundColor Green
        } else {
            Write-Host "   [X]  Not enough free disk space ($freeMb MB); 500 MB is required." -ForegroundColor Red
            $ok = $false
        }
    } catch { }

    if (Test-VCRuntime) {
        Write-Host '   [OK] Microsoft Visual C++ 2015-2022 Runtime (x64)' -ForegroundColor Green
    } elseif (Install-VCRuntime) {
        Write-Host '   [OK] Microsoft Visual C++ 2015-2022 Runtime (x64) installed' -ForegroundColor Green
    } else {
        $ok = $false
    }

    return $ok
}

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
# ---------------------------------------------------------------- edition state
# نشانهٔ نسخهٔ نصب‌شده بیرون از پوشهٔ دادهٔ برنامه نگه داشته می‌شود (رجیستری کاربر
# و یک فایل در %APPDATA%) تا با حذف اطلاعات یا نصب دوباره نه پاک شود و نه مهلت
# آزمایشی از نو شروع شود. اگر یکی از دو نسخه دست‌کاری شود، قدیمی‌ترین تاریخ
# شروع ملاک است.
$MachineKey = 'HKCU:\Software\AmirHesab'
$AnchorFile = Join-Path (Join-Path $env:APPDATA $Slug) 'install.json'

function Get-MachineState {
    $state = @{ Edition = ''; TrialStart = '' }
    if (Test-Path $MachineKey) {
        try {
            $props = Get-ItemProperty -Path $MachineKey -ErrorAction Stop
            if ($props.Edition) { $state.Edition = [string]$props.Edition }
            if ($props.TrialStart) { $state.TrialStart = [string]$props.TrialStart }
        } catch { }
    }
    if (Test-Path $AnchorFile) {
        try {
            $json = Get-Content -Raw -Encoding UTF8 $AnchorFile | ConvertFrom-Json
            if (-not $state.Edition -and $json.edition) { $state.Edition = [string]$json.edition }
            if ($json.trial_start) {
                if (-not $state.TrialStart -or ([string]$json.trial_start) -lt $state.TrialStart) {
                    $state.TrialStart = [string]$json.trial_start
                }
            }
        } catch { }
    }
    $state.Edition = $state.Edition.ToLower()
    return $state
}

function Save-MachineState([string]$EditionValue, [string]$TrialStart) {
    $state = Get-MachineState
    if ($state.TrialStart) {
        if (-not $TrialStart -or $state.TrialStart -lt $TrialStart) { $TrialStart = $state.TrialStart }
    }
    $stamp = (Get-Date).ToString('s')
    if (-not (Test-Path $MachineKey)) { New-Item -Path $MachineKey -Force | Out-Null }
    Set-ItemProperty -Path $MachineKey -Name 'Edition' -Value $EditionValue
    Set-ItemProperty -Path $MachineKey -Name 'TrialStart' -Value ([string]$TrialStart)
    Set-ItemProperty -Path $MachineKey -Name 'InstalledAt' -Value $stamp
    $dir = Split-Path -Parent $AnchorFile
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $payload = [pscustomobject]@{ edition = $EditionValue; trial_start = [string]$TrialStart; installed_at = $stamp } | ConvertTo-Json -Compress
    [System.IO.File]::WriteAllText($AnchorFile, $payload, (New-Object System.Text.UTF8Encoding($false)))
}

function Get-TrialEnd([string]$Start) {
    if (-not $Start -or $Start.Length -lt 10) { return $null }
    try { return ([datetime]::ParseExact($Start.Substring(0, 10), 'yyyy-MM-dd', $null)).AddDays($TrialDays - 1) } catch { return $null }
}

# برداشتن کامل نسخهٔ دمو پیش از نصب نسخهٔ اصلی (اطلاعات برنامه دست نمی‌خورد).
function Remove-DemoEdition {
    Get-Process -Name 'AmirHesab' -ErrorAction SilentlyContinue | ForEach-Object {
        try { $_.Kill() } catch { }
    }
    Start-Sleep -Milliseconds 500
    foreach ($folder in @((Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'),
                          ([Environment]::GetFolderPath('Desktop')))) {
        foreach ($name in @($ShortcutName, $ShortcutAscii)) {
            $path = Join-Path $folder "$name.lnk"
            if (Test-Path $path) { Remove-Item $path -Force -ErrorAction SilentlyContinue }
        }
    }
    $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$Slug"
    if (Test-Path $key) { Remove-Item $key -Recurse -Force -ErrorAction SilentlyContinue }
    if (Test-Path $Target) { Remove-Item $Target -Recurse -Force -ErrorAction SilentlyContinue }
}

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

# ---------------------------------------------------------------- edition gate
# نسخهٔ دمو و نسخهٔ اصلی روی یک ویندوز با هم نمی‌نشینند.
$machineState = Get-MachineState
if ($Edition -eq 'demo') {
    if ($machineState.Edition -eq 'full') {
        Write-Host 'The full version of this program is already installed on this computer.' -ForegroundColor Red
        Write-Host 'The demo edition cannot be installed next to the full version.' -ForegroundColor Yellow
        Write-Host 'Nothing on this computer was changed.' -ForegroundColor Yellow
        exit 1
    }
    $trialEnd = Get-TrialEnd $machineState.TrialStart
    if ($trialEnd -and (Get-Date).Date -gt $trialEnd.Date) {
        Write-Host "The demo edition on this computer expired on $($trialEnd.ToString('yyyy-MM-dd'))." -ForegroundColor Red
        Write-Host 'Install the full version to keep using the program.' -ForegroundColor Yellow
        Write-Host 'Nothing on this computer was changed.' -ForegroundColor Yellow
        exit 1
    }
} elseif ($machineState.Edition -eq 'demo') {
    Write-Host 'The demo edition is installed on this computer.' -ForegroundColor Yellow
    Write-Host 'Removing the demo edition and installing the full version in its place...' -ForegroundColor Yellow
    Remove-DemoEdition
}

if (-not (Test-Path (Join-Path $Source 'AmirHesab.exe'))) {
    Write-Host 'The "app" folder was not found next to this installer.' -ForegroundColor Red
    Write-Host "Please extract the whole setup zip first, then run install.cmd again." -ForegroundColor Red
    if (-not $Silent) { Read-Host "Press Enter to close" }
    exit 1
}

# نسخهٔ قدیمی‌تر از نسخهٔ نصب‌شده نصب نمی‌شود؛ به‌روزرسانی فقط رو به جلوست و
# برگشتن به نسخهٔ قبلی (حتی با نصب دوبارهٔ بستهٔ قدیمی) ممکن نیست.
if ($IsUpdate -and $OldVersion) {
    $older = $false
    try { $older = ([version]$Version) -lt ([version]$OldVersion) } catch { $older = $false }
    if ($older) {
        Write-Host ''
        Write-Host "This package ($Version) is OLDER than the installed version ($OldVersion)." -ForegroundColor Red
        Write-Host 'Downgrading is not supported: install the newer package instead.' -ForegroundColor Yellow
        Write-Host 'Nothing on this computer was changed.' -ForegroundColor Yellow
        # install.cmd بعد از کد خروج غیرصفر خودش می‌ایستد؛ در حالت بی‌صدا
        # (به‌روزرسان داخلی) هیچ پرسشی نباید پیش بیاید.
        exit 1
    }
}

# پیش‌نیازها پیش از هر تغییری روی این رایانه بررسی و در صورت نبود نصب می‌شوند.
if (-not (Test-Prerequisites)) {
    Write-Host ''
    Write-Host 'Installation stopped: the prerequisites above could not be met.' -ForegroundColor Red
    Write-Host 'Nothing on this computer was changed.' -ForegroundColor Yellow
    # install.cmd خودش پس از کد خروج غیرصفر با pause می‌ایستد؛ در حالت
    # بی‌صدا (به‌روزرسان داخلی) هم هیچ پرسشی نباید پیش بیاید.
    exit 1
}
Write-Host ''

# ---------------------------------------------------------------- license key
# نصب تازه بدون کد لایسنس معتبر انجام نمی‌شود. بررسی امضا و وابستگی کد به همین
# رایانه فقط در خود برنامه پیاده شده است؛ پس نصب‌کننده همان exe داخل بسته را با
# فرمان‌های لایسنس صدا می‌زند (پنجرهٔ برنامه باز نمی‌شود).
# در حالت -Silent (به‌روزرسانی از داخل برنامه) لایسنس قبلاً در خود برنامه بررسی
# و مصرف شده است، پس دوباره پرسیده نمی‌شود.
$appExe = Join-Path $Source 'AmirHesab.exe'

function Invoke-AppLicense([string[]]$Arguments) {
    $outFile = Join-Path ([System.IO.Path]::GetTempPath()) `
        ("ah-license-" + [guid]::NewGuid().ToString('N') + ".txt")
    $previous = $env:AMIRHESAB_OUTPUT_FILE
    $code = 2
    try {
        # پنجره‌ای‌بودن exe باعث می‌شود نوشتن در کنسول ممکن نباشد؛ نتیجه در
        # همین فایل نوشته می‌شود و کد خروج هم بررسی می‌گردد.
        $env:AMIRHESAB_OUTPUT_FILE = $outFile
        $process = Start-Process -FilePath $appExe -ArgumentList $Arguments `
            -Wait -PassThru -WindowStyle Hidden
        $code = $process.ExitCode
    } catch {
        $code = 2
    } finally {
        if ($null -eq $previous) {
            Remove-Item Env:\AMIRHESAB_OUTPUT_FILE -ErrorAction SilentlyContinue
        } else {
            $env:AMIRHESAB_OUTPUT_FILE = $previous
        }
    }
    $text = ''
    if (Test-Path $outFile) {
        try { $text = (Get-Content -Raw -Encoding UTF8 $outFile).Trim() } catch { $text = '' }
        Remove-Item $outFile -Force -ErrorAction SilentlyContinue
    }
    return [pscustomobject]@{ Code = $code; Text = $text }
}

$licenseOk = $false
if ($Edition -eq 'demo') {
    # نسخهٔ دمو کد لایسنس نمی‌خواهد؛ مهلت آزمایشی از همین نصب شمرده می‌شود.
    $licenseOk = $true
    Write-Host "   Demo edition: no license key needed. The $TrialDays-day trial starts now." -ForegroundColor Green
}
if ($licenseOk) {
    Write-Host ''
} elseif ($Silent) {
    if ($LicenseKey) {
        $result = Invoke-AppLicense @('--activate-license', $LicenseKey.Trim())
        if ($result.Code -ne 0) {
            Write-Host "   [X] $($result.Text)" -ForegroundColor Red
            Write-Host 'Update stopped: the license key is not valid for this computer.' -ForegroundColor Red
            exit 1
        }
        Write-Host "   [OK] $($result.Text)" -ForegroundColor Green
    }
    $licenseOk = $true
} else {
    Write-Host ''
    $state = Invoke-AppLicense @('--license-status')
    $hadLicense = ($state.Code -eq 0)
    if ($hadLicense) {
        Write-Step "License: $($state.Text)"
        Write-Host '   Press Enter to keep this license, or paste a new license key.' -ForegroundColor Yellow
    } else {
        Write-Step 'A license key is required to install this program.'
        $codeInfo = Invoke-AppLicense @('--request-code')
        Write-Host '   Request code for this computer:' -ForegroundColor Yellow
        Write-Host "   $($codeInfo.Text)" -ForegroundColor White
        Write-Host '   Send this code to the seller, then paste the license key below.' -ForegroundColor Yellow
        Write-Host '   Example: AHES1.payload.signature' -ForegroundColor DarkGray
    }
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        if ($hadLicense) {
            $entered = Read-Host '   License key (Enter = keep current license)'
        } else {
            $entered = Read-Host '   License key'
        }
        if (-not $entered) {
            if ($hadLicense) { $licenseOk = $true; break }
            Write-Host '   A license key is required; ask the seller for a key.' -ForegroundColor Red
            continue
        }
        $result = Invoke-AppLicense @('--activate-license', $entered.Trim())
        if ($result.Code -eq 0) {
            $licenseOk = $true
            Write-Host "   [OK] $($result.Text)" -ForegroundColor Green
            break
        }
        Write-Host "   [X] $($result.Text)" -ForegroundColor Red
    }
    if (-not $licenseOk) {
        Write-Host ''
        Write-Host 'Installation stopped: a valid license key is required.' -ForegroundColor Red
        Write-Host 'Nothing on this computer was changed.' -ForegroundColor Yellow
        exit 1
    }
}
Write-Host ''

if ($Edition -eq 'demo') {
    # نصب دوبارهٔ دمو: هر اطلاعاتی که در نسخهٔ آزمایشی قبلی ثبت شده پاک
    # می‌شود، ولی تاریخ شروع مهلت (در رجیستری و %APPDATA%) می‌ماند؛ پس با
    # نصب دوباره مهلت تازه شروع نمی‌شود.
    if (Test-Path $DataDir) {
        Remove-Item $DataDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host '   Previous demo data was deleted (a fresh demo starts empty).' -ForegroundColor Yellow
    }
    Save-MachineState 'demo' ((Get-Date).ToString('yyyy-MM-dd'))
    Write-Host '   Demo install recorded for this computer.' -ForegroundColor Green
    $trialEnd = Get-TrialEnd (Get-MachineState).TrialStart
    if ($trialEnd) {
        Write-Host "   Trial ends on $($trialEnd.ToString('yyyy-MM-dd'))." -ForegroundColor Yellow
    }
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

# ثبت نسخهٔ تازه در «قفل نسخه»: از همین لحظه نسخهٔ قبلی روی این رایانه اجرا
# نمی‌شود، حتی اگر کاربر هنوز برنامهٔ تازه را باز نکرده باشد.
$stateDir = Join-Path $env:LOCALAPPDATA 'AmirHesab'
try {
    New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
    $statePath = Join-Path $stateDir 'install-state.json'
    $recorded = ''
    if (Test-Path $statePath) {
        try { $recorded = [string](Get-Content -Raw $statePath | ConvertFrom-Json).version } catch { $recorded = '' }
    }
    $keepOld = $false
    if ($recorded) {
        try { if ([version]$recorded -gt [version]$Version) { $keepOld = $true } } catch { $keepOld = $false }
    }
    if (-not $keepOld) {
        $stamp = [pscustomobject]@{ version = $Version; updated_at = ((Get-Date).ToString('s')) }
        $json = $stamp | ConvertTo-Json -Compress
        # بدون BOM نوشته می‌شود تا برنامه بتواند آن را بخواند
        $utf8 = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($statePath, $json, $utf8)
        Write-Step "Version lock updated: older versions will not start on this computer from now on"
    }
} catch {
    Write-Host "   (The version lock will be updated by the app on its first start.)" -ForegroundColor Yellow
}

$exePath = Join-Path $Target 'AmirHesab.exe'

if ($Edition -ne 'demo') {
    # نسخهٔ اصلی روی این ویندوز ثبت می‌شود تا نصب نسخهٔ دمو روی آن ممکن نباشد.
    Save-MachineState 'full' ''
}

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

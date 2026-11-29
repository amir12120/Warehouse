"""به‌روزرسان برنامه: بررسی نسخهٔ جدید در گیت‌هاب، دانلود و نصب خودکار.

هدف: کاربر در تب «تنظیمات» فقط یک دکمه بزند و برنامه بدون کار اضافه به نسخهٔ
جدید برسد، در حالی که اطلاعاتش (که بیرون از پوشهٔ برنامه است) دست‌نخورده
می‌ماند.

جریان کار:

۱. ``fetch_latest`` آخرین انتشار را از API گیت‌هاب می‌خواند و اگر API در دسترس
   نبود، از تغییرمسیر صفحهٔ Releases همان نسخه را می‌فهمد (برای شبکه‌هایی که
   api.github.com را محدود می‌کنند).
۲. ``download`` فایل zip را با گزارش درصد دانلود، در پوشهٔ موقت ذخیره و
   سلامت آرشیو را بررسی می‌کند.
۳. ``prepare_update`` بسته را در پوشهٔ موقت باز می‌کند، وجود فایل‌های لازم را
   می‌سنجد و یک اسکریپت کمکی می‌سازد که صبر می‌کند برنامه بسته شود، نصب‌کننده
   را در حالت بی‌صدا (``install.ps1 -Silent``) اجرا می‌کند و دوباره برنامه را
   باز می‌کند.
۴. فقط HTTPS و فقط دامنهٔ گیت‌هاب/آدرس همان انتشار پذیرفته می‌شود.

این ماژول هیچ توکن یا رمزی لازم ندارد؛ انتشارها عمومی‌اند.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .. import VERSION

REPO = "amir12120/Warehouse"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
API_ASSET = f"https://api.github.com/repos/{REPO}/releases/assets/{{asset_id}}"
WEB_LATEST = f"https://github.com/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
SETUP_NAME = "AmirHesab-Setup-{version}-win-x64.zip"
USER_AGENT = f"AmirHesab-Updater/{VERSION}"

# فقط این دامنه‌ها برای دانلود پذیرفته می‌شوند تا آدرسِ آلوده اجرا نشود.
_ALLOWED_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com",
                  "release-assets.githubusercontent.com")
_ALLOWED_SCHEMES = ("https",)
# توکن فقط به همین دامنه‌ها فرستاده می‌شود (نه به CDN امضاشدهٔ مقصد).
_AUTH_HOSTS = ("api.github.com", "github.com")
TOKEN_ENV = "AMIRHESAB_GITHUB_TOKEN"
TOKEN_FILES = ("github_token.txt", "github_update_token.txt")

_CHUNK = 64 * 1024


class UpdateError(Exception):
    """خطای به‌روزرسانی با پیام فارسی قابل نمایش به کاربر."""


# ------------------------------------------------------------------ نسخه‌ها
_VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


def parse_version(text: Any) -> Tuple[int, int, int]:
    """«v1.3.0» یا «1.3.0» → (1, 3, 0)؛ ورودی نامعتبر خطای روشن می‌دهد."""
    if isinstance(text, (tuple, list)) and len(text) == 3:
        try:
            return int(text[0]), int(text[1]), int(text[2])
        except (TypeError, ValueError):
            raise UpdateError(f"شمارهٔ نسخه قابل خواندن نیست: {text!r}")
    match = _VERSION_RE.search(str(text or ""))
    if not match:
        raise UpdateError(f"شمارهٔ نسخه قابل خواندن نیست: {text!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def version_text(version: Tuple[int, int, int]) -> str:
    return ".".join(str(part) for part in version)


def is_newer(latest: Any, current: Any = VERSION) -> bool:
    """آیا نسخهٔ ``latest`` از ``current`` تازه‌تر است؟"""
    return parse_version(latest) > parse_version(current)


# ------------------------------------------------------------------ توکن (اختیاری)
def token_paths() -> Tuple[Path, ...]:
    """مسیرهای ممکن فایل توکن؛ فقط برای مخزن خصوصی لازم است.

    توکن هرگز داخل برنامه یا مخزن کد قرار نمی‌گیرد و در پیام‌ها چاپ نمی‌شود.
    """
    base = os.environ.get("AMIRHESAB_DATA_DIR")
    if not base:
        root = (os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
                or str(Path.home()))
        base = str(Path(root) / "AmirHesab")
    return tuple(Path(base) / name for name in TOKEN_FILES)


def _token() -> str:
    """خواندن توکن از متغیر محیطی یا فایل محلی (بدون چاپ مقدار)."""
    from_env = (os.environ.get(TOKEN_ENV) or "").strip()
    if from_env:
        return from_env
    for path in token_paths():
        try:
            if path.is_file():
                text = path.read_text(encoding="utf-8").strip()
                if text:
                    return text
        except OSError:
            continue
    return ""


def _require_license() -> None:
    """دانلود و نصب نسخهٔ جدید فقط با لایسنس معتبرِ همین رایانه انجام می‌شود."""
    from . import licensing
    try:
        licensing.require()
    except licensing.LicenseError as exc:
        raise UpdateError(str(exc))


# ------------------------------------------------------------------ بررسی نسخه
class _AuthStrippingRedirect(urllib.request.HTTPRedirectHandler):
    """هنگام تغییر مسیر به CDN، هدر توکن را حذف می‌کند."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            from urllib.parse import urlparse
            host = (urlparse(newurl).hostname or "").lower()
            if host not in _AUTH_HOSTS:
                new.remove_header("Authorization")
                for key in list(new.headers):
                    if key.lower() == "authorization":
                        new.headers.pop(key, None)
                for key in list(getattr(new, "unredirected_hdrs", {})):
                    if key.lower() == "authorization":
                        new.unredirected_hdrs.pop(key, None)
        return new


_OPENER = urllib.request.build_opener(_AuthStrippingRedirect)


def _request(url: str, timeout: float, *, accept: str = "*/*",
             token: str = "") -> urllib.request.Request:
    from urllib.parse import urlparse
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if token and (urlparse(url).hostname or "").lower() in _AUTH_HOSTS:
        headers["Authorization"] = f"Bearer {token}"
    return urllib.request.Request(url, headers=headers)


def _open(url: str, timeout: float, *, accept: str = "*/*", token: str = ""):
    return _OPENER.open(_request(url, timeout, accept=accept, token=token),
                        timeout=timeout)


def _fetch_json(url: str, timeout: float, token: str = "") -> Dict[str, Any]:
    with _open(url, timeout, accept="application/vnd.github+json", token=token) as response:
        import json
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise UpdateError("پاسخ گیت‌هاب قابل خواندن نبود.")
    return payload


def _release_from_json(payload: Dict[str, Any]) -> Dict[str, Any]:
    version = parse_version(payload.get("tag_name") or payload.get("name"))
    assets = payload.get("assets") or []
    chosen = None
    for asset in assets:
        name = str(asset.get("name") or "")
        if name.endswith(".zip") and name == SETUP_NAME.format(version=version_text(version)):
            chosen = asset
            break
    if chosen is None:
        for asset in assets:
            name = str(asset.get("name") or "").lower()
            if name.endswith(".zip") and ("setup" in name or "win-x64" in name):
                chosen = asset
                break
    if chosen is None:
        for asset in assets:
            if str(asset.get("name") or "").lower().endswith(".zip"):
                chosen = asset
                break
    if chosen is None:
        raise UpdateError("در این انتشار فایل نصب ویندوزی پیدا نشد؛ از صفحهٔ دانلود، "
                          "دستی دریافت کنید.")
    return {
        "version": version,
        "tag": str(payload.get("tag_name") or f"v{version_text(version)}"),
        "name": str(payload.get("name") or ""),
        "notes": str(payload.get("body") or ""),
        "url": str(chosen.get("browser_download_url") or ""),
        "asset_id": int(chosen.get("id") or 0),
        "size": int(chosen.get("size") or 0),
        "published_at": str(payload.get("published_at") or ""),
        "source": "api",
    }


def _version_from_redirect(timeout: float) -> Tuple[int, int, int]:
    """وقتی API در دسترس نیست، نسخه را از تغییرمسیر releases/latest می‌خوانیم."""
    with _open(WEB_LATEST, timeout) as response:
        final_url = response.geturl()
    match = re.search(r"/tag/v?(\d+\.\d+\.\d+)", final_url)
    if not match:
        raise UpdateError("نسخهٔ آخر از صفحهٔ گیت‌هاب خوانده نشد.")
    return parse_version(match.group(1))


def fetch_latest(timeout: float = 15.0, need_license: bool = True) -> Dict[str, Any]:
    """آخرین انتشار را پیدا می‌کند؛ اول API و بعد صفحهٔ Releases.

    ``need_license=False`` فقط برای «خبر دادن» در شروع برنامه است: کاربر باید
    بدون داشتن لایسنس هم بفهمد نسخهٔ تازه‌ای آمده است؛ خودِ دانلود و نصب
    همیشه لایسنس معتبر می‌خواهد.
    """
    if need_license:
        _require_license()
    token = _token()
    api_problem = ""
    try:
        payload = _fetch_json(API_LATEST, timeout, token=token)
        return _release_from_json(payload)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError,
            ValueError, UpdateError) as exc:
        api_problem = str(exc)
    try:
        version = _version_from_redirect(timeout)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError,
            ValueError, UpdateError) as exc:
        hint = ("" if token else
                "\n\nاگر مخزن برنامه خصوصی است، فایل «github_token.txt» را در پوشهٔ "
                "دادهٔ برنامه بگذارید یا صفحهٔ دانلود را دستی باز کنید.")
        raise UpdateError(
            "بررسی نسخهٔ جدید ممکن نشد. اینترنت یا دسترسی به گیت‌هاب را بررسی کنید "
            "و دوباره تلاش کنید.\n\n"
            f"جزئیات: {exc}" + (f"\n(API: {api_problem})" if api_problem else "") + hint)
    return {
        "version": version,
        "tag": f"v{version_text(version)}",
        "name": "",
        "notes": "",
        "url": (f"https://github.com/{REPO}/releases/download/"
                f"v{version_text(version)}/{SETUP_NAME.format(version=version_text(version))}"),
        "asset_id": 0,
        "size": 0,
        "published_at": "",
        "source": "web",
    }


# ------------------------------------------------------------------ دانلود
def download_dir() -> Path:
    """پوشهٔ دانلود بسته‌های به‌روزرسانی (داخل پوشهٔ موقت ویندوز)."""
    return Path(tempfile.gettempdir()) / "AmirHesab" / "updates"


def setup_name(version: Any) -> str:
    """نام فایل بستهٔ نصب همان نسخه (همان نامی که انتشار گیت‌هاب دارد)."""
    return SETUP_NAME.format(version=version_text(parse_version(version)))


def cleanup_downloads(keep: Optional[Path] = None) -> List[Path]:
    """پاک کردن بسته‌ها و پوشه‌های به‌روزرسانیِ باقی‌مانده.

    پس از نصب موفق، اسکریپت کمکی خودِ فایل دانلودشده را پاک می‌کند؛ این تابع
    بازماندهٔ اجراهای نیمه‌کاره (قطعی برق، لغو نصب) را در شروع برنامه جمع
    می‌کند تا فایل حجیم دانلودی روی دیسک کاربر نماند.
    """
    removed: List[Path] = []
    keep_path = Path(keep) if keep is not None else None
    candidates: List[Path] = []
    for folder in (download_dir(), Path(tempfile.gettempdir())):
        try:
            candidates.extend(folder.glob("AmirHesabUpdate-*"))
        except OSError:
            continue
    # پوشهٔ دانلود و مسیر قدیمی (نسخه‌های پیش از 1.18.6 که بسته را مستقیم در
    # پوشهٔ AmirHesab می‌گذاشتند) هر دو پاک می‌شوند.
    for folder in (download_dir(), Path(tempfile.gettempdir()) / "AmirHesab"):
        try:
            candidates.extend(folder.glob("*.zip"))
            candidates.extend(folder.glob("*.zip.part"))
        except OSError:
            continue
    for path in candidates:
        if keep_path is not None and path == keep_path:
            continue
        try:
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
        except OSError:
            continue
        removed.append(path)
    return removed


def _check_url(url: str) -> None:
    from urllib.parse import urlparse
    parsed = urlparse(url)
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise UpdateError("آدرس دانلود باید https باشد.")
    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_HOSTS:
        raise UpdateError(f"آدرس دانلود از دامنهٔ مورد اعتماد نیست: {host}")


ProgressCallback = Callable[[int, Optional[int]], None]


def download(url: str, dest: Path, expected_size: int = 0,
             progress: Optional[ProgressCallback] = None,
             timeout: float = 60.0, asset_id: int = 0) -> Path:
    """دانلود بستهٔ نصب با گزارش درصد و بررسی سلامت آرشیو.

    برای مخزن خصوصی، اگر توکن محلی موجود باشد از API دارایی انتشار استفاده
    می‌شود؛ توکن هرگز در فایل یا پیام چاپ نمی‌شود.
    """
    _require_license()
    token = _token()
    # فقط برای مخزن خصوصی از API دارایی استفاده می‌شود؛ برای انتشار عمومی،
    # همان آدرس معمولی دانلود کافی و امن‌تر است.
    if token and asset_id:
        url = API_ASSET.format(asset_id=int(asset_id))
    _check_url(url)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    if partial.exists():
        partial.unlink()
    try:
        with _open(url, timeout, token=token,
                   accept="application/octet-stream" if (asset_id and token) else "*/*"
                   ) as response:
            total = expected_size or int(response.headers.get("Content-Length") or 0) or None
            done = 0
            last_report = 0
            with open(partial, "wb") as handle:
                while True:
                    chunk = response.read(_CHUNK)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if progress and (done - last_report >= 256 * 1024 or done == total):
                        last_report = done
                        progress(done, total)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
        if partial.exists():
            try:
                partial.unlink()
            except OSError:
                pass
        raise UpdateError("دانلود بستهٔ به‌روزرسانی کامل نشد. اتصال اینترنت را بررسی "
                          f"کنید و دوباره تلاش کنید.\n\nجزئیات: {exc}")
    if not partial.exists() or partial.stat().st_size == 0:
        raise UpdateError("فایل دانلودشده خالی است؛ دوباره تلاش کنید.")
    if expected_size and partial.stat().st_size != expected_size:
        size = partial.stat().st_size
        partial.unlink(missing_ok=True)
        raise UpdateError(f"حجم فایل دانلودشده ({size} بایت) با فایل رسمی "
                          f"({expected_size} بایت) نمی‌خواند. دوباره تلاش کنید.")
    if progress:
        progress(partial.stat().st_size, expected_size or partial.stat().st_size)
    try:
        with zipfile.ZipFile(partial) as archive:
            broken = archive.testzip()
            if broken:
                raise UpdateError(f"فایل نصب خراب است (عضو آسیب‌دیده: {broken}).")
            names = set(archive.namelist())
            if not any(name.endswith("install.ps1") for name in names):
                raise UpdateError("این فایل، بستهٔ نصب برنامه نیست (install.ps1 ندارد).")
    except zipfile.BadZipFile as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError(f"فایل دانلودشده یک آرشیو معتبر نیست: {exc}")
    os.replace(partial, dest)
    return dest


# ------------------------------------------------------------------ باز کردن بسته
def _safe_target(root: Path, member: str) -> Path:
    name = member.replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise UpdateError("بستهٔ نصب مسیر غیرمجاز دارد.")
    target = (root / name).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError:
        raise UpdateError("بستهٔ نصب مسیر غیرمجاز دارد.")
    return target


def extract(zip_path: Path, target_dir: Path) -> Path:
    """باز کردن امن آرشیو (بدون اجازهٔ نوشتن بیرون از پوشهٔ مقصد)."""
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(Path(zip_path)) as archive:
        for member in archive.infolist():
            _safe_target(target_dir, member.filename)
        archive.extractall(target_dir)
    entries = [entry for entry in target_dir.iterdir()]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return target_dir


def verify_package(root: Path) -> Path:
    """اطمینان از کامل بودن بستهٔ بازشده؛ پوشهٔ نصب را برمی‌گرداند."""
    root = Path(root)
    installer = root / "install.ps1"
    exe = root / "app" / "AmirHesab.exe"
    if not installer.is_file():
        raise UpdateError("فایل نصب (install.ps1) در بسته پیدا نشد.")
    if not exe.is_file():
        raise UpdateError("فایل اجرایی برنامه در بستهٔ نصب پیدا نشد.")
    return root


# ------------------------------------------------------------------ نصب
def default_install_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "Programs" / "AmirHesab"


def installed_exe() -> Path:
    return default_install_dir() / "AmirHesab.exe"


def is_installed() -> bool:
    return installed_exe().is_file()


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


# اسکریپت کمکی: تا بسته شدن برنامه صبر می‌کند، نصب بی‌صدا را اجرا می‌کند و
# دوباره برنامه را باز می‌کند. جدا از برنامه اجرا می‌شود تا فایل exe قفل نماند.
_HELPER = r"""param(
    [int]$AppPid,
    [string]$SetupDir,
    [string]$ExePath,
    [string]$LogPath,
    [string]$ZipPath
)
$ErrorActionPreference = 'Continue'
try { New-Item -ItemType Directory -Force -Path (Split-Path $LogPath) | Out-Null } catch { }
function Log($text) {
    try {
        $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text
        Add-Content -Path $LogPath -Value $line -Encoding UTF8
    } catch { }
}
Log "شروع به‌روزرسانی؛ انتظار برای بسته شدن برنامه (PID $AppPid)"
for ($i = 0; $i -lt 240; $i++) {
    if (-not (Get-Process -Id $AppPid -ErrorAction SilentlyContinue)) { break }
    Start-Sleep -Milliseconds 500
}
Start-Sleep -Milliseconds 700
$installer = Join-Path $SetupDir 'install.ps1'
if (-not (Test-Path $installer)) {
    Log "فایل نصب پیدا نشد: $installer"
    exit 1
}
Log "اجرای نصب‌کنندهٔ بی‌صدا"
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$process = Start-Process -FilePath $powershell -ArgumentList @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$installer`"", '-Silent'
) -Wait -PassThru -WindowStyle Hidden
Log "نصب‌کننده با کد $($process.ExitCode) تمام شد"
if ($process.ExitCode -ne 0) {
    Log "به‌روزرسانی ناموفق بود؛ برنامهٔ فعلی دست‌نخورده است."
    # کاربر نباید بعد از شکست نصب، بدون برنامه بماند؛ نسخهٔ قبلی را باز کن.
    if (Test-Path $ExePath) {
        Log "اجرای دوبارهٔ نسخهٔ قبلی"
        Start-Process -FilePath $ExePath
    }
    exit $process.ExitCode
}
if (-not (Test-Path $ExePath)) {
    Log "فایل اجرایی در مقصد نیست: $ExePath"
    exit 1
}
Log "اجرای دوبارهٔ برنامه"
Start-Process -FilePath $ExePath
# نصب تمام شد؛ فایل دانلودی و بستهٔ بازشده روی دیسک کاربر نمی‌ماند.
Log "پاک کردن فایل دانلودی و بستهٔ نصب"
if ($SetupDir -and (Test-Path $SetupDir)) {
    Remove-Item -LiteralPath $SetupDir -Recurse -Force -ErrorAction SilentlyContinue
}
if ($ZipPath -and (Test-Path $ZipPath)) {
    Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue
}
exit 0
"""


def prepare_update(zip_path: Path, version: Any, app_pid: Optional[int] = None,
                   install_dir: Optional[Path] = None) -> Dict[str, Any]:
    """بسته را باز و آماده می‌کند و اسکریپت کمکی را می‌سازد (هنوز اجرا نمی‌کند)."""
    _require_license()
    version_tuple = parse_version(version)
    # نسخهٔ قدیمی‌تر یا مساوی نصب نمی‌شود؛ نه با اشتباه کاربر و نه با یک بستهٔ
    # دست‌کاری‌شده. (به‌روزرسانی فقط رو به جلوست.)
    if version_tuple <= parse_version(VERSION):
        raise UpdateError(
            f"بستهٔ نسخهٔ {version_text(version_tuple)} از نسخهٔ فعلی برنامه "
            f"({VERSION}) قدیمی‌تر یا برابر آن است و نصب نمی‌شود.")
    target = Path(install_dir) if install_dir else default_install_dir()
    work = Path(tempfile.gettempdir()) / f"AmirHesabUpdate-{version_text(version_tuple)}"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    root = verify_package(extract(Path(zip_path), work / "package"))
    helper = work / "apply_update.ps1"
    helper.write_text(_HELPER, encoding="utf-8-sig")
    log_path = work / "update.log"
    return {
        "version": version_tuple,
        "setup_dir": root,
        "helper": helper,
        "log": log_path,
        "exe": target / "AmirHesab.exe",
        "install_dir": target,
        "app_pid": int(app_pid if app_pid is not None else os.getpid()),
        "zip": str(Path(zip_path)),
        "work": str(work),
    }


def _powershell() -> str:
    candidate = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / \
        "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if candidate.is_file():
        return str(candidate)
    return "powershell.exe"


# پرچم‌های شروع فرایند کمکی.
#
# DETACHED_PROCESS اینجا کار نمی‌کند: powershell با آن بی‌درنگ و با کد خروج ۰
# بسته می‌شود و هیچ خطی از اسکریپت اجرا نمی‌شود؛ نتیجه همان چیزی بود که کاربر
# دید: برنامه بسته می‌شد، ولی نسخهٔ قبلی سر جایش می‌ماند. با
# CREATE_NO_WINDOW پنجرهٔ کنسول دیده نمی‌شود و CREATE_NEW_PROCESS_GROUP هم
# باعث می‌شود فرایند کمکی به بسته شدن برنامهٔ والد وابسته نباشد.
_CREATE_NO_WINDOW = 0x08000000
_CREATE_NEW_PROCESS_GROUP = 0x00000200
# چند لحظه صبر می‌کنیم تا اگر فرایند کمکی بلافاصله خطا داد، همان‌جا دیده شود.
STARTUP_WAIT = 0.8


def _spawn(args: List[str], cwd: Path) -> subprocess.Popen:
    """شروع یک فرایند پس‌زمینهٔ بی‌پنجره که بعد از بسته شدن برنامه زنده می‌ماند."""
    return subprocess.Popen(
        args, creationflags=_CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP,
        close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, cwd=str(cwd))


def launch_helper(prepared: Dict[str, Any]) -> subprocess.Popen:
    """اسکریپت کمکی را جدا از برنامه اجرا می‌کند تا بعد از بسته شدن هم بماند."""
    if sys.platform != "win32":
        raise UpdateError("نصب خودکار فقط روی ویندوز پشتیبانی می‌شود.")
    command = [
        _powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(prepared["helper"]),
        "-AppPid", str(prepared["app_pid"]),
        "-SetupDir", str(prepared["setup_dir"]),
        "-ExePath", str(prepared["exe"]),
        "-LogPath", str(prepared["log"]),
        "-ZipPath", str(prepared.get("zip") or ""),
    ]
    try:
        process = _spawn(command, Path(prepared["setup_dir"]))
    except OSError as exc:
        raise UpdateError(f"شروع نصب‌کننده ممکن نشد: {exc}")
    time.sleep(STARTUP_WAIT)
    if process.poll() not in (None, 0):
        raise UpdateError(
            "نصب‌کننده نتوانست شروع شود. فایل گزارش را ببینید:\n"
            f"{prepared['log']}")
    # اسکریپت کمکی اولین کارش نوشتن همین گزارش است؛ اگر ساخته نشده باشد
    # یعنی فرایند واقعاً اجرا نشده و نباید بی‌صدا رها شود.
    if not Path(prepared["log"]).exists():
        raise UpdateError(
            "نصب‌کنندهٔ به‌روزرسانی شروع نشد. یک بار دیگر تلاش کنید؛ اگر تکرار شد، "
            "بستهٔ تازه را دستی از صفحهٔ انتشار دانلود و نصب کنید:\n"
            f"{prepared['log']}")
    # نصب شروع شد؛ کلید لایسنس همین‌جا مصرف می‌شود تا برای نصب بعدی کلید تازه
    # لازم باشد. اگر دانلود یا نصب شروع نمی‌شد، کلید دست‌نخورده می‌ماند.
    from . import licensing
    try:
        licensing.consume()
    except licensing.LicenseError:
        pass
    return process


def backup_before_update(store, version: Any) -> Path:
    """پشتیبان با نام نسخه‌دار، پیش از هر تغییر فایل‌های برنامه."""
    from .db import backups_dir
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = backups_dir() / (
        f"amirhesab-before-update-v{VERSION}-to-v{version_text(parse_version(version))}"
        f"-{stamp}.db")
    store.backup_to(target)
    return target


def install_notes(notes: str, limit: int = 1400) -> str:
    """خلاصهٔ یادداشت نسخه برای نمایش در پنجرهٔ تأیید، با متن فارسی."""
    text = (notes or "").strip()
    if len(text) > limit:
        text = text[:limit].rstrip() + "…"
    return text

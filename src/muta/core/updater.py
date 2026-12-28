"""GitHub Releases otomatik güncelleme servisi (Muta).

Herkese açık GitHub deposunun Releases bölümünden API anahtarı gerekmeden
son sürümü denetler, MutaSetup-*.exe dosyasını güvenli biçimde indirir ve
uygulama kapandıktan sonra sessiz kurulumla günceller.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from muta import __version__

DEFAULT_GITHUB_REPO = "mert2091/Muta"
MAX_UPDATE_BYTES = 1024 * 1024 * 1024  # 1 GB üst sınır (MutaSetup ~311 MB)

_ALLOWED_GITHUB_HOSTS = {
    "github.com",
    "www.github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "github-releases.githubusercontent.com",
    "codeload.github.com",
}

_STRIPPED_ENV_KEYS = (
    "_MEIPASS2",
    "PYTHONHOME",
    "PYTHONPATH",
    "TCL_LIBRARY",
    "TK_LIBRARY",
)


def is_safe_github_url(url: str) -> bool:
    """URL'nin yalnızca HTTPS ve izinli GitHub alan adlarından biri olduğunu doğrular."""
    if not url or not isinstance(url, str):
        return False
    try:
        parsed = urllib.parse.urlparse(url.strip())
    except Exception:
        return False
    if parsed.scheme.lower() != "https":
        return False
    host = (parsed.hostname or "").lower()
    if host in _ALLOWED_GITHUB_HOSTS:
        return True
    if host.endswith(".githubusercontent.com"):
        return True
    return False


class _SafeGitHubRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Her HTTP yönlendirmesinde hedefin güvenli HTTPS GitHub/CDN adresi olduğunu doğrular."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        if not is_safe_github_url(resolved):
            raise urllib.error.URLError("Güvenli olmayan yönlendirme adresi engellendi.")
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def _build_safe_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(_SafeGitHubRedirectHandler())


def parse_version_tuple(ver: str) -> tuple[int, ...]:
    """'v3.3.1' veya '3.3.1' dizesini karşılaştırılabilir tam sayı demetine çevirir."""
    cleaned = (ver or "").strip().lstrip("vV")
    nums = re.findall(r"\d+", cleaned)
    if not nums:
        return (0,)
    return tuple(int(n) for n in nums[:4])


def is_newer_version(latest: str, current: str = __version__) -> bool:
    a = parse_version_tuple(latest)
    b = parse_version_tuple(current)
    max_len = max(len(a), len(b))
    a_pad = a + (0,) * (max_len - len(a))
    b_pad = b + (0,) * (max_len - len(b))
    return a_pad > b_pad


def select_installer_asset(assets: list[dict]) -> tuple[str, str, int]:
    """Release varlıkları arasından önce *setup*.exe, yoksa herhangi bir güvenli .exe seçer."""
    preferred: tuple[str, str, int] | None = None
    fallback: tuple[str, str, int] | None = None

    for asset in assets or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").strip()
        cand_url = str(asset.get("browser_download_url") or "").strip()
        size = int(asset.get("size") or 0)
        low_name = name.lower()
        if not low_name.endswith(".exe") or not is_safe_github_url(cand_url):
            continue
        if "setup" in low_name:
            preferred = (cand_url, name, max(0, size))
            break
        if fallback is None:
            fallback = (cand_url, name, max(0, size))

    if preferred is not None:
        return preferred
    if fallback is not None:
        return fallback
    return ("", "", 0)


@dataclass
class UpdateCheckResult:
    ok: bool
    update_available: bool = False
    current_version: str = __version__
    latest_version: str = ""
    release_notes: str = ""
    download_url: str = ""
    asset_name: str = ""
    asset_size: int = 0
    release_page_url: str = ""
    error_message: str = ""


def check_for_updates(
    repo: str = DEFAULT_GITHUB_REPO,
    current_version: str = __version__,
    timeout: int = 12,
) -> UpdateCheckResult:
    """Herkese açık GitHub Releases API'sinden son sürümü denetler."""
    clean_repo = (repo or "").strip().strip("/")
    if not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", clean_repo):
        return UpdateCheckResult(
            ok=False,
            current_version=current_version,
            error_message="Geçersiz GitHub depo adresi.",
        )

    api_url = f"https://api.github.com/repos/{clean_repo}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Muta-Updater/{current_version}",
        },
    )

    try:
        opener = _build_safe_opener()
        with opener.open(req, timeout=timeout) as resp:
            payload = json.loads(resp.read(2 * 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return UpdateCheckResult(
                ok=False,
                current_version=current_version,
                error_message="Depo veya yayınlanmış sürüm (Release) bulunamadı.",
            )
        if exc.code == 403:
            return UpdateCheckResult(
                ok=False,
                current_version=current_version,
                error_message="GitHub istek sınırına ulaşıldı. Biraz sonra tekrar deneyin.",
            )
        return UpdateCheckResult(
            ok=False,
            current_version=current_version,
            error_message=f"GitHub sunucusundan hata döndü (HTTP {exc.code}).",
        )
    except urllib.error.URLError:
        return UpdateCheckResult(
            ok=False,
            current_version=current_version,
            error_message="İnternet bağlantısı yok veya GitHub'a ulaşılamıyor.",
        )
    except Exception:
        return UpdateCheckResult(
            ok=False,
            current_version=current_version,
            error_message="Güncelleme denetlenirken beklenmeyen bir hata oluştu.",
        )

    tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
    notes = str(payload.get("body") or "Bu sürüm için açıklama girilmemiş.").strip()
    fallback_page = f"https://github.com/{clean_repo}/releases"
    raw_html_url = str(payload.get("html_url") or fallback_page)
    html_url = raw_html_url if is_safe_github_url(raw_html_url) else fallback_page

    download_url, asset_name, asset_size = select_installer_asset(payload.get("assets") or [])
    newer = is_newer_version(tag, current_version) if tag else False

    return UpdateCheckResult(
        ok=True,
        update_available=newer,
        current_version=current_version,
        latest_version=tag if tag.startswith(("v", "V")) else (f"v{tag}" if tag else ""),
        release_notes=notes,
        download_url=download_url,
        asset_name=asset_name,
        asset_size=asset_size,
        release_page_url=html_url,
    )


def download_update_file(
    download_url: str,
    asset_name: str = "MutaSetup.exe",
    on_progress: Callable[[int, int], None] | None = None,
    timeout: int = 60,
) -> Path:
    """Kurulum dosyasını güvenli HTTPS GitHub adresinden indirir ve PE başlığını doğrular."""
    if not download_url or not is_safe_github_url(download_url):
        raise ValueError("Güvenli olmayan veya geçersiz güncelleme bağlantısı engellendi.")

    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", (asset_name or "MutaSetup.exe").strip())
    if not safe_name.lower().endswith(".exe"):
        safe_name = f"{safe_name}.exe"

    tmp_dir = Path(tempfile.mkdtemp(prefix="muta_update_"))
    dest_path = tmp_dir / safe_name

    req = urllib.request.Request(
        download_url,
        headers={"User-Agent": f"Muta-Updater/{__version__}"},
    )
    opener = _build_safe_opener()
    try:
        with opener.open(req, timeout=timeout) as resp:
            headers = getattr(resp, "headers", None) or {}
            total = int(headers.get("Content-Length") or 0)
            if total > MAX_UPDATE_BYTES:
                raise ValueError("Güncelleme dosyası izin verilen maksimum boyutu aşıyor.")

            downloaded = 0
            chunk_size = 131072
            with open(dest_path, "wb") as out:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > MAX_UPDATE_BYTES:
                        raise ValueError("Güncelleme dosyası izin verilen maksimum boyutu aşıyor.")
                    out.write(chunk)
                    if on_progress:
                        on_progress(downloaded, total)

        with open(dest_path, "rb") as handle:
            magic = handle.read(2)
        if magic != b"MZ":
            raise ValueError("İndirilen dosya geçerli bir Windows kurulum dosyası (.exe) değil.")
    except Exception:
        try:
            if dest_path.exists():
                dest_path.unlink()
            tmp_dir.rmdir()
        except OSError:
            pass
        raise

    return dest_path


def sanitized_subprocess_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """PyInstaller alt süreç DLL çakışmalarını önlemek için ortam değişkenlerini temizler."""
    env = dict(os.environ if base_env is None else base_env)
    for key in _STRIPPED_ENV_KEYS:
        env.pop(key, None)
    return env


def build_updater_batch_script(pid: int, relaunch_frozen: bool = True) -> str:
    """Uygulamanın kapanmasını bekleyip kurulumu sessiz çalıştıran ASCII+CRLF betik üretir."""
    relaunch_line = 'if exist "%MUTA_TARGET_EXE%" start "" "%MUTA_TARGET_EXE%"\r\n' if relaunch_frozen else ""
    return (
        "@echo off\r\n"
        "setlocal DisableDelayedExpansion\r\n"
        "timeout /t 2 /nobreak >nul\r\n"
        ":waitloop\r\n"
        f'tasklist /FI "PID eq {int(pid)}" 2>nul | find /I "{int(pid)}" >nul\r\n'
        "if not errorlevel 1 (\r\n"
        "  timeout /t 1 /nobreak >nul\r\n"
        "  goto waitloop\r\n"
        ")\r\n"
        'start /wait "" "%MUTA_SETUP%" /SILENT /NORESTART /SP- /CLOSEAPPLICATIONS\r\n'
        f"{relaunch_line}"
        'del /f /q "%MUTA_SETUP%" >nul 2>&1\r\n'
        'del /f /q "%~f0" >nul 2>&1\r\n'
    )


def launch_installer_and_prepare_exit(setup_path: Path) -> Path:
    """Güncelleyici .bat betiğini temiz ortamla başlatır ve betik yolunu döndürür."""
    abs_setup = Path(setup_path).resolve()
    bat_path = abs_setup.parent / "muta_apply_update.bat"
    is_frozen = bool(getattr(sys, "frozen", False))
    target_exe = os.path.abspath(sys.executable) if is_frozen else ""

    script = build_updater_batch_script(os.getpid(), relaunch_frozen=is_frozen)
    bat_path.write_text(script, encoding="ascii", errors="ignore", newline="")

    env = sanitized_subprocess_env()
    env["MUTA_SETUP"] = str(abs_setup)
    env["MUTA_TARGET_EXE"] = target_exe

    creationflags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
    subprocess.Popen(["cmd", "/c", str(bat_path)], env=env, creationflags=creationflags)
    return bat_path

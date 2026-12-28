from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from muta.core.job_object import WindowsJobObject
from muta.core.settings import app_data_dir


def _deep_merge(dst: dict[str, Any], src: dict[str, Any]) -> dict[str, Any]:
    for key, value in src.items():
        if isinstance(value, dict) and isinstance(dst.get(key), dict):
            _deep_merge(dst[key], value)
        else:
            dst[key] = value
    return dst


def default_engine_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate = Path(sys._MEIPASS) / "engine"  # type: ignore[attr-defined]
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parents[3] / "bin" / "engine"


def verify_sha256(file_path: Path, expected_hex: str = "") -> dict[str, Any]:
    if not file_path.is_file():
        raise FileNotFoundError(f"Dosya bulunamadı: {file_path}")
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    actual = h.hexdigest().lower()
    exp = (expected_hex or "").strip().lower()
    matched = (actual == exp) if exp else None
    return {
        "path": str(file_path),
        "sha256": actual,
        "expected": exp,
        "matched": matched,
    }


class DownloadEngine:
    """
    Runs the embedded portable download engine (`muta-engine.exe --background`)
    as a headless, OS-Job-bound sidecar and controls it over its loopback IPC API
    (`data/ipc.json` -> `127.0.0.1:<port>` with Bearer token + HMAC health proof).
    """

    def __init__(
        self,
        engine_dir: Path | None = None,
        job_object: WindowsJobObject | None = None,
        data_dir: Path | None = None,
    ) -> None:
        self.engine_dir = (engine_dir or default_engine_dir()).resolve()
        self.engine_exe = self.engine_dir / "muta-engine.exe"
        self.native_host_exe = self.engine_dir / "muta-native-host.exe"
        if data_dir is not None:
            self.data_dir = Path(data_dir).resolve()
        elif getattr(sys, "frozen", False):
            self.data_dir = (app_data_dir() / "engine_data").resolve()
        else:
            self.data_dir = self.engine_dir / "data"
        # NOTE: Precompiled Rust binary expects these internal protocol/file names:
        # PRISM_DATA_DIR, prism.db, x-prism-challenge, prism-ipc-health-v1:
        self.db_path = self.data_dir / "prism.db"
        self.ipc_path = self.data_dir / "ipc.json"
        self._job = job_object
        self._owns_job = job_object is None
        if self._job is None:
            try:
                self._job = WindowsJobObject()
            except Exception:
                self._job = None

        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._ipc: dict[str, Any] | None = None
        self._ready = False
        self._last_error = ""

    @property
    def is_available(self) -> bool:
        return self.engine_exe.is_file()

    @property
    def is_ready(self) -> bool:
        return self._ready and self._ipc is not None

    @property
    def last_error(self) -> str:
        return self._last_error

    def _spawn_kwargs(self) -> dict[str, Any]:
        kw: dict[str, Any] = {
            "cwd": str(self.engine_dir),
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "stdin": subprocess.DEVNULL,
        }
        if sys.platform == "win32":
            kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        return kw

    def _read_ipc(self) -> dict[str, Any] | None:
        if not self.ipc_path.is_file():
            return None
        try:
            data = json.loads(self.ipc_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("port") and data.get("token"):
                return data
        except Exception:
            pass
        return None

    def _verify_health(self, ipc: dict[str, Any], timeout: float = 1.5) -> bool:
        port = int(ipc["port"])
        token = str(ipc["token"])
        challenge = secrets.token_hex(16)
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/health",
            headers={
                "Authorization": f"Bearer {token}",
                "x-prism-challenge": challenge,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return False
        if not body.get("ok"):
            return False
        if ipc.get("challenge"):
            expected_proof = hmac.new(
                token.encode("utf-8"),
                f"prism-ipc-health-v1:{challenge}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            return hmac.compare_digest(str(body.get("proof") or ""), expected_proof)
        return True

    def _db_has_schema(self) -> bool:
        if not self.db_path.is_file():
            return False
        try:
            with sqlite3.connect(str(self.db_path), timeout=2.0) as conn:
                row = conn.execute(
                    "SELECT value FROM meta WHERE key='schema_version'"
                ).fetchone()
                return bool(row and int(str(row[0])) >= 1)
        except Exception:
            return False

    def _apply_headless_settings(
        self,
        default_download_dir: str,
        default_connections: int = 32,
        auto_categorize: bool = True,
    ) -> None:
        """Patches the engine's SQLite settings row so it runs headless with automation enabled."""
        if not self._db_has_schema():
            return
        overrides: dict[str, Any] = {
            "automation": {"enabled": True},
            "general": {
                "launchAtStartup": False,
                "startMinimized": True,
                "closeToTray": True,
                "hideTrayIcon": True,
                "showCaptureDialog": False,
                "skipDialogForCategorized": True,
                "showProgressWindow": False,
                "showCompletionDialog": False,
                "notifications": False,
                "checkUpdates": False,
            },
            "downloads": {
                "defaultDir": str(default_download_dir),
                "useCategoryFolders": bool(auto_categorize),
                "defaultConnections": max(1, min(32, int(default_connections))),
                "maxConnections": 32,
                "conflict": "rename",
                "continueOnStart": True,
            },
            "clipboard": {"monitor": False, "ask": False},
            "announcements": {"enabled": False},
        }
        with sqlite3.connect(str(self.db_path), timeout=5.0) as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key='settings'"
            ).fetchone()
            current: dict[str, Any] = {}
            if row and row[0]:
                try:
                    parsed = json.loads(row[0])
                    if isinstance(parsed, dict):
                        current = parsed
                except Exception:
                    current = {}
            merged = _deep_merge(current, overrides)
            conn.execute(
                "INSERT INTO settings(key, value) VALUES ('settings', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (json.dumps(merged, ensure_ascii=False),),
            )
            conn.commit()
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            except Exception:
                pass

    def _launch_engine(self) -> subprocess.Popen:
        env = os.environ.copy()
        env["PRISM_DATA_DIR"] = str(self.data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            [str(self.engine_exe), "--background"],
            env=env,
            **self._spawn_kwargs(),
        )
        if self._job is not None:
            self._job.assign_popen(proc)
        return proc

    def _terminate_proc(self, proc: subprocess.Popen | None) -> None:
        if proc is None:
            return
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3.0)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=2.0)
                except Exception:
                    pass

    def _wait_for_ipc(self, timeout: float = 12.0) -> dict[str, Any] | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._proc is not None and self._proc.poll() is not None:
                return None
            ipc = self._read_ipc()
            if ipc and self._verify_health(ipc, timeout=1.0):
                return ipc
            time.sleep(0.2)
        return None

    def start(
        self,
        default_download_dir: str,
        default_connections: int = 32,
        auto_categorize: bool = True,
        timeout: float = 15.0,
    ) -> bool:
        with self._lock:
            if not self.is_available:
                self._last_error = f"İndirme motoru bulunamadı: {self.engine_exe}"
                return False

            # Reuse already running verified instance (if it also allows automation)
            existing = self._read_ipc()
            if existing and self._verify_health(existing, timeout=1.0):
                self._ipc = existing
                try:
                    info = self._post_json("/v1/control", {"type": "info"})
                    if info.get("enabled"):
                        self._ready = True
                        self._last_error = ""
                        return True
                except Exception:
                    pass

            try:
                # CRITICAL: On a fresh DB, let the engine run its own Db::migrate() first
                # because it executes CREATE TABLE without IF NOT EXISTS when schema_version < 1.
                if not self._db_has_schema():
                    boot = self._launch_engine()
                    self._proc = boot
                    boot_ipc = self._wait_for_ipc(timeout=10.0)
                    self._terminate_proc(boot)
                    self._proc = None
                    time.sleep(0.6)
                    if not boot_ipc and not self._db_has_schema():
                        self._last_error = "İndirme motoru ilk veritabanını oluşturamadı."
                        return False

                # Remove stale ipc.json before clean launch
                try:
                    if self.ipc_path.is_file():
                        self.ipc_path.unlink()
                except Exception:
                    pass

                self._apply_headless_settings(
                    default_download_dir=default_download_dir,
                    default_connections=default_connections,
                    auto_categorize=auto_categorize,
                )

                self._proc = self._launch_engine()
                ipc = self._wait_for_ipc(timeout=timeout)
                if not ipc:
                    self._last_error = "İndirme motoru IPC sunucusuna bağlanılamadı."
                    return False

                self._ipc = ipc
                self._ready = True
                self._last_error = ""
                return True
            except Exception as exc:
                self._last_error = str(exc)
                self._ready = False
                return False

    def _post_json(self, path: str, payload: dict[str, Any], timeout: float = 10.0) -> dict[str, Any]:
        with self._lock:
            ipc = self._ipc or self._read_ipc()
            if not ipc:
                raise RuntimeError("İndirme motoru henüz hazır değil.")
            port = int(ipc["port"])
            token = str(ipc["token"])

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}",
            data=data,
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"İndirme motoru HTTP {exc.code}: {body[:160]}") from exc

    def info(self) -> dict[str, Any]:
        return self._post_json("/v1/control", {"type": "info"})

    def list_downloads(self, status: str = "all", search: str = "", limit: int = 200) -> list[dict[str, Any]]:
        res = self._post_json(
            "/v1/control",
            {"type": "list", "status": status, "search": search, "limit": max(1, min(500, limit))},
        )
        if not res.get("ok"):
            raise RuntimeError((res.get("error") or {}).get("message", "Liste alınamadı."))
        return list(res.get("downloads") or [])

    def add_urls(
        self,
        urls: list[str],
        folder: str | None = None,
        file_name: str | None = None,
        quality: str = "best",
    ) -> list[dict[str, Any]]:
        clean = [u.strip() for u in urls if (u or "").strip()]
        if not clean:
            return []
        payload: dict[str, Any] = {"type": "add", "urls": clean[:200], "quality": quality}
        if folder:
            payload["folder"] = str(Path(folder).resolve())
        if file_name and len(clean) == 1:
            payload["fileName"] = file_name
        res = self._post_json("/v1/control", payload, timeout=25.0)
        if not res.get("ok"):
            raise RuntimeError((res.get("error") or {}).get("message", "İndirme eklenemedi."))
        return list(res.get("added") or [])

    def add_browser_capture(self, payload: dict[str, Any]) -> dict[str, Any]:
        msg = dict(payload)
        msg.setdefault("type", "download")
        return self._post_json("/v1/message", msg)

    def pause(self, ids: list[str] | None = None, all_items: bool = False) -> dict[str, Any]:
        msg: dict[str, Any] = {"type": "pause"}
        if all_items:
            msg["all"] = True
        elif ids:
            msg["ids"] = list(ids)
        return self._post_json("/v1/control", msg)

    def resume(self, ids: list[str] | None = None, all_items: bool = False) -> dict[str, Any]:
        msg: dict[str, Any] = {"type": "resume"}
        if all_items:
            msg["all"] = True
        elif ids:
            msg["ids"] = list(ids)
        return self._post_json("/v1/control", msg)

    def remove(self, ids: list[str]) -> dict[str, Any]:
        return self._post_json("/v1/control", {"type": "remove", "ids": list(ids)})

    def set_speed_limit(self, bytes_per_sec: int) -> dict[str, Any]:
        bps = max(0, int(bytes_per_sec))
        return self._post_json("/v1/control", {"type": "limit", "bytesPerSecond": bps})

    def update_settings(
        self,
        default_download_dir: str,
        default_connections: int = 32,
        auto_categorize: bool = True,
        restart_if_running: bool = False,
    ) -> bool:
        """Updates the engine's SQLite settings row and optionally restarts our own sidecar process."""
        with self._lock:
            if not self._db_has_schema():
                return False
            self._apply_headless_settings(
                default_download_dir=default_download_dir,
                default_connections=default_connections,
                auto_categorize=auto_categorize,
            )
            if restart_if_running and self._proc is not None and self._proc.poll() is None:
                self._terminate_proc(self._proc)
                self._proc = None
                try:
                    if self.ipc_path.is_file():
                        self.ipc_path.unlink()
                except Exception:
                    pass
                self._proc = self._launch_engine()
                ipc = self._wait_for_ipc(timeout=12.0)
                if not ipc:
                    self._ready = False
                    self._ipc = None
                    self._last_error = "İndirme motoru ayar güncellemesi sonrası yeniden başlatılamadı."
                    return False
                self._ipc = ipc
                self._ready = True
                self._last_error = ""
            return True

    def browser_integration_status(self) -> dict[str, Any]:
        native_present = self.native_host_exe.is_file()
        result: dict[str, Any] = {
            "available": False,
            "nativeHostPresent": native_present,
            "chromiumExtDir": str(self.engine_dir / "extension" / "chromium"),
            "firefoxExtDir": str(self.engine_dir / "extension" / "firefox"),
            "browsers": [],
        }
        if not native_present:
            return result
        try:
            proc = subprocess.run(
                [str(self.native_host_exe), "status"],
                capture_output=True,
                text=True,
                timeout=6.0,
                **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                browsers = json.loads(proc.stdout)
                result["browsers"] = browsers
                if isinstance(browsers, list):
                    installed = [b for b in browsers if isinstance(b, dict) and b.get("installed")]
                    pool = installed if installed else [b for b in browsers if isinstance(b, dict)]
                    registered_any = any(bool(b.get("registered") and b.get("pointsToThisHost")) for b in pool)
                else:
                    registered_any = False
                result["available"] = bool(native_present and registered_any)
        except Exception as exc:
            result["error"] = str(exc)
        return result

    def repair_browser_integration(self) -> dict[str, Any]:
        if not self.native_host_exe.is_file():
            raise FileNotFoundError("muta-native-host.exe bulunamadı.")
        proc = subprocess.run(
            [str(self.native_host_exe), "register"],
            capture_output=True,
            text=True,
            timeout=10.0,
            **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}),
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "Köprü kaydı başarısız oldu.")
        return json.loads(proc.stdout) if proc.stdout.strip() else {"ok": True}

    def stop(self) -> None:
        with self._lock:
            self._terminate_proc(self._proc)
            self._proc = None
            self._ready = False
            self._ipc = None
            if self._owns_job and self._job is not None:
                try:
                    self._job.close()
                except Exception:
                    pass

from __future__ import annotations

import ctypes
import functools
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from dataclasses import asdict, fields
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QMimeData, QObject, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QDrag, QKeySequence, QShortcut
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from muta import __version__
from muta.core.catalog import FeatureCatalog, file_category, file_ext
from muta.core.library_store import LibraryStore
from muta.core.settings import SettingsStore, set_windows_autostart
from muta.core.toolchain import Toolchain
from muta.core.transaction import ExportTransaction
from muta.core.updater import (
    DEFAULT_GITHUB_REPO,
    check_for_updates,
    download_update_file,
    is_safe_github_url,
    launch_installer_and_prepare_exit,
)
from muta.engines.archive_engine import ArchiveEngine
from muta.engines.game_guard import detect_running_game
from muta.engines.hf_client import inspect_hf_repo, parse_hf_input
from muta.engines.download_engine import DownloadEngine, verify_sha256
from muta.engines.router import ConversionResult, ConversionRouter
from muta.engines.web_download_engine import (
    VALID_COOKIES,
    WebDownloadError,
    WebMediaProbe,
    classify_download_error,
    detect_social_platform,
)
from muta.ui.editors.compress_dialog import CompressDialog
from muta.ui.editors.image_bg_dialog import ImageBgDialog
from muta.ui.editors.image_censor_dialog import ImageCensorDialog
from muta.ui.editors.image_crop_dialog import ImageCropDialog
from muta.ui.editors.image_edit_dialog import ImageEditDialog
from muta.ui.editors.media_trim_dialog import MediaTrimDialog
from muta.ui.editors.metadata_dialog import MetadataConfirmDialog
from muta.ui.editors.pdf_organize_dialog import PdfOrganizeDialog
from muta.ui.editors.pdf_split_dialog import PdfSplitDialog
from muta.ui.editors.photo_studio_dialog import PhotoStudioDialog
from muta.ui.editors.qr_create_dialog import QrCreateDialog
from muta.ui.editors.qr_result_dialog import QrResultDialog
from muta.ui.editors.share_dialog import ShareDialog
from muta.ui.float_shelf import FloatShelf
from muta.ui.theme import build_stylesheet
from muta.ui.tray import make_app_icon
from muta.ui.wheel_overlay import WheelOverlay, _play_tick
from muta.win32.context_menu import set_windows_context_menu

_SOCIAL_PLATFORMS = {"instagram", "tiktok", "twitter", "pinterest", "reddit", "youtube"}


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args) -> None:
        pass


class _LocalDistServer:
    """frontend/dist statik dosyalarını yalnızca 127.0.0.1 üzerinde rastgele portta sunar."""

    def __init__(self, dist_dir: Path) -> None:
        handler = functools.partial(_QuietHandler, directory=str(dist_dir))
        self._httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        self._httpd.daemon_threads = True
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/index.html"

    def stop(self) -> None:
        try:
            self._httpd.shutdown()
            self._httpd.server_close()
        except Exception:
            pass


def _frontend_dist_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "frontend_dist"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[3] / "frontend" / "dist"


def _fmt_size(size_bytes: int) -> str:
    if size_bytes >= 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{max(1, size_bytes // 1024)} KB"


def _set_dwm_window_style(hwnd: int, dark: bool) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.wintypes.HWND(hwnd),
            20,  # DWMWA_USE_IMMERSIVE_DARK_MODE
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
        corner_pref = ctypes.c_int(2)  # DWMWCP_ROUND (Windows 11 rounded corners)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.wintypes.HWND(hwnd),
            33,  # DWMWA_WINDOW_CORNER_PREFERENCE
            ctypes.byref(corner_pref),
            ctypes.sizeof(corner_pref),
        )
    except Exception:
        pass


class _JobWorker(QThread):
    finished_ok = Signal(object)
    failed = Signal(str)
    failed_detail = Signal(object)

    def __init__(self, fn, parent=None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            self.finished_ok.emit(self._fn())
        except Exception as exc:
            self.failed_detail.emit(exc if isinstance(exc, WebDownloadError) else None)
            self.failed.emit(str(exc))


class PeraBridge(QObject):
    """React (QWebEngineView) <-> Python (PySide6) iki yönlü QWebChannel köprüsü."""

    stateChanged = Signal(str)

    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self._win = window

    @Slot(result=str)
    def getState(self) -> str:
        return self._win.snapshot_json()

    @Slot(str)
    def setTab(self, tab_id: str) -> None:
        self._win.set_active_tab(tab_id)

    @Slot()
    def chooseFiles(self) -> None:
        self._win.choose_files()

    @Slot()
    def pasteClipboard(self) -> None:
        self._win.paste_from_clipboard()

    @Slot(str)
    def removeFile(self, path_str: str) -> None:
        self._win.remove_file(path_str)

    @Slot()
    def clearFiles(self) -> None:
        self._win.clear_files()

    @Slot(str, str)
    def runConvert(self, fmt: str, paths_json: str) -> None:
        files = [Path(p) for p in json.loads(paths_json)] if paths_json else self._win.selected_files()
        if files:
            self._win.run_conversion(files, fmt)

    @Slot(str)
    def runBatchConvert(self, items_json: str) -> None:
        try:
            items = json.loads(items_json)
        except Exception:
            return
        if isinstance(items, list) and items:
            self._win.run_batch_convert(items)

    @Slot(str, str)
    def runRecipe(self, recipe_id: str, paths_json: str) -> None:
        files = [Path(p) for p in json.loads(paths_json)] if paths_json else self._win.selected_files()
        if files and recipe_id:
            self._win.run_recipe(recipe_id, files)

    @Slot(str, str)
    def runTool(self, tool_id: str, paths_json: str) -> None:
        files = [Path(p) for p in json.loads(paths_json)] if paths_json else self._win.selected_files()
        if files:
            self._win.run_tool_interactive(tool_id, files)

    @Slot(str, str)
    def runFileAction(self, action_id: str, paths_json: str) -> None:
        files = [Path(p) for p in json.loads(paths_json)] if paths_json else self._win.selected_files()
        if files:
            self._win._run_file_action(action_id, files)

    @Slot(str)
    def openWheel(self, mode: str) -> None:
        self._win.open_wheel_for_selected(mode or "tools")

    @Slot()
    def openFloatShelf(self) -> None:
        self._win.shelf.show()
        self._win.shelf.raise_()

    @Slot()
    def openSettings(self) -> None:
        self._win.open_settings_window()

    @Slot()
    def startWindowDrag(self) -> None:
        wh = self._win.windowHandle()
        if wh is not None:
            wh.startSystemMove()

    @Slot()
    def minimizeWindow(self) -> None:
        self._win.showMinimized()

    @Slot()
    def closeWindow(self) -> None:
        self._win.close()

    @Slot(str)
    def revealPath(self, path_str: str) -> None:
        p = Path(path_str)
        if p.exists():
            self._win._reveal_in_explorer(p)
        elif p.parent.exists():
            os.startfile(str(p.parent))  # type: ignore[attr-defined]

    @Slot(str)
    def copyPathText(self, path_str: str) -> None:
        QApplication.clipboard().setText(path_str)
        self._win.set_status("Dosya yolu panoya kopyalandı.")

    @Slot(str, int, result=str)
    def getPdfPagePreview(self, path_str: str, page_index: int) -> str:
        return self._win.render_pdf_page_data_url(Path(path_str), int(page_index))

    @Slot(str, str)
    def startFileDrag(self, path_str: str, target_format: str) -> None:
        self._win.start_native_file_drag(Path(path_str), (target_format or "").strip().lower().lstrip("."))

    @Slot(str)
    def sendDownloadToBench(self, path_str: str) -> None:
        p = Path(path_str)
        if p.exists():
            self._win.add_files([p])
        else:
            self._win.set_status("Dosya diskte bulunamadı.")

    @Slot()
    def clearLibrary(self) -> None:
        self._win.library.clear()
        self._win.push_state()

    # ----- Smart Unified Download / Engine / Hugging Face / Social -----

    @Slot(str)
    def submitSmartUrl(self, url: str) -> None:
        self._win.submit_smart_url(url)

    @Slot(str)
    def addDownloadBatch(self, urls_json: str) -> None:
        try:
            urls = json.loads(urls_json)
            if isinstance(urls, list):
                self._win.add_engine_urls([str(u) for u in urls])
        except Exception as exc:
            self._win.set_status(f"Toplu link hatası: {exc}")

    @Slot(str, str)
    def downloadHfFiles(self, urls_json: str, subfolder: str) -> None:
        try:
            urls = json.loads(urls_json)
            if isinstance(urls, list):
                self._win.download_hf_files([str(u) for u in urls], subfolder)
        except Exception as exc:
            self._win.set_status(f"Model indirme hatası: {exc}")

    @Slot()
    def clearHfRepo(self) -> None:
        self._win.clear_hf_repo()

    @Slot()
    def clearWebProbe(self) -> None:
        self._win.clear_web_probe()

    @Slot(str, str)
    def downloadAction(self, action: str, ids_json: str) -> None:
        try:
            ids = json.loads(ids_json) if ids_json else []
            if not isinstance(ids, list):
                ids = []
            self._win.run_engine_action(action, [str(x) for x in ids])
        except Exception as exc:
            self._win.set_status(f"İşlem hatası: {exc}")

    @Slot(int)
    def setSpeedLimitMbps(self, mbps: int) -> None:
        self._win.set_speed_limit_mbps(mbps)

    @Slot(bool)
    def toggleGameMode(self, enabled: bool) -> None:
        self._win.toggle_game_mode(enabled)

    @Slot(str, str)
    def verifyFileSha256(self, path_str: str, expected: str) -> None:
        self._win.verify_file_sha256(path_str, expected)

    @Slot()
    def clearShaResult(self) -> None:
        self._win._sha_result = None
        self._win.push_state()

    @Slot()
    def repairBrowserBridge(self) -> None:
        self._win.repair_browser_bridge()

    @Slot(str)
    def openExtensionFolder(self, browser: str) -> None:
        self._win.open_extension_folder(browser)

    @Slot(str)
    def probeWebUrl(self, url: str) -> None:
        self._win.probe_web_media(url)

    @Slot(str, str)
    def probeWebUrlWithCookies(self, url: str, cookies_browser: str) -> None:
        b = (cookies_browser or "none").strip().lower()
        override = b if b in VALID_COOKIES else None
        self._win.probe_web_media(url, cookies_override=override)

    @Slot(str)
    def copyText(self, text: str) -> None:
        QApplication.clipboard().setText(text or "")
        self._win.set_status("Panoya kopyalandı.")

    @Slot(str, str, int, str)
    def downloadWeb(self, url: str, mode: str, max_height: int, selected_items_json: str = "[]") -> None:
        try:
            parsed = json.loads(selected_items_json) if selected_items_json else []
            if not isinstance(parsed, list):
                parsed = []
            cleaned = [int(x) for x in parsed if isinstance(x, int) and x > 0]
        except Exception:
            cleaned = []

        probe_items = self._win._web_probe.get("items") or []
        if mode == "photos" and len(probe_items) > 1 and not cleaned:
            self._win.set_status("İndirmek için en az bir öğe seçin.")
            return

        selected = cleaned or None
        self._win.start_web_download(
            url,
            mode,
            max_height if max_height > 0 else None,
            selected_items=selected,
        )

    @Slot(result=str)
    def pasteWebLink(self) -> str:
        text = QApplication.clipboard().text().strip()
        return text if text.startswith(("http://", "https://", "magnet:", "hf:")) else ""

    @Slot()
    def chooseWebDir(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self._win, "İndirme Klasörü", self._win.settings.value.web_download_dir
        )
        if d:
            changed = d != self._win.settings.value.web_download_dir
            self._win.settings.value.web_download_dir = d
            self._win.settings.save()
            if changed and self._win._enable_sidecar and self._win.download_engine.is_available:
                self._win._sync_engine_settings_async()
            self._win.push_state()

    @Slot()
    def chooseCustomOutDir(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self._win, "Özel Çıktı Klasörü", self._win.settings.value.custom_output_dir or str(Path.home())
        )
        if d:
            self._win.settings.value.custom_output_dir = d
            self._win.settings.save()
            self._win.push_state()

    @Slot(str)
    def saveSettings(self, raw_json: str) -> None:
        self._win.apply_settings_json(raw_json)

    @Slot()
    def testSound(self) -> None:
        _play_tick(self._win.settings.value.sound_volume)

    @Slot()
    def rescanTools(self) -> None:
        self._win.refresh_browser_status_async()
        self._win.push_state()
        self._win.set_status("Araçlar ve tarayıcı köprüsü yeniden tarandı.")

    @Slot()
    def checkForUpdates(self) -> None:
        self._win.check_for_updates_async(silent=False)

    @Slot()
    def installUpdate(self) -> None:
        self._win.download_and_install_update_async()

    @Slot()
    def dismissUpdate(self) -> None:
        self._win.dismiss_update_banner()

    @Slot()
    def openReleasePage(self) -> None:
        self._win.open_release_page()


class MainWindow(QMainWindow):
    _engine_poll_ready = Signal(object)
    _engine_status_ready = Signal(bool, str)
    _browser_status_ready = Signal(object)
    _async_status = Signal(str)
    _update_state_ready = Signal(object)
    quit_requested = Signal()
    wheel_enabled_changed = Signal(bool)
    hotkey_changed = Signal(str)

    def __init__(
        self,
        catalog: FeatureCatalog,
        settings: SettingsStore,
        library: LibraryStore,
        toolchain: Toolchain,
        enable_sidecar: bool = True,
    ) -> None:
        super().__init__()
        self.catalog = catalog
        self.settings = settings
        self.library = library
        self.toolchain = toolchain
        self.router = ConversionRouter(toolchain)
        self.download_engine = DownloadEngine()
        self._enable_sidecar = enable_sidecar

        self._workers: list[_JobWorker] = []
        self._open_dialogs: list[QDialog] = []
        self._files: list[Path] = []
        self._busy = False
        self._active_jobs: list[dict[str, Any]] = []
        self._job_seq = 0
        self._job_progress_timer = QTimer(self)
        self._job_progress_timer.setInterval(450)
        self._job_progress_timer.timeout.connect(self._tick_job_progress)
        self._status_text = "Hazır"
        self._active_tab = "bench"
        self._probe_seq = 0
        self._web_probe: dict[str, Any] = {
            "loading": False,
            "text": "",
            "url": "",
            "platform": "",
            "platformLabel": "",
            "suggestedMode": "photos",
            "availableModes": [],
            "availableHeights": [],
            "photoCount": 0,
            "hasVideo": False,
            "items": [],
            "probeSeq": 0,
        }
        self._hf_repo: dict[str, Any] | None = None
        self._hf_loading = False
        self._hf_error = ""
        self._sha_result: dict[str, Any] | None = None
        self._web_download_active = False
        self._active_web_jobs = 0
        self._web_download_label = ""
        self._local_downloads: list[dict[str, Any]] = []
        self._cleanup_temp_drag_dirs(max_age_sec=3600.0)
        self._preview_cache: dict[tuple[str, int], str] = {}
        self._last_result: dict[str, Any] | None = None
        self._last_submitted_url = ""
        self._last_submitted_at = 0.0

        # Live Download Engine + Game Guard state
        self._engine_starting = enable_sidecar and self.download_engine.is_available
        self._engine_ready = False
        self._engine_error = ""
        self._engine_downloads: list[dict[str, Any]] = []
        self._prev_engine_statuses: dict[str, str] = {}
        self._active_game: str | None = None
        self._last_game_check = 0.0
        self._last_applied_limit_bps: int | None = None
        self._poll_in_flight = False
        self._browser_status: dict[str, Any] = {
            "available": self.download_engine.native_host_exe.is_file(),
            "chromiumExtDir": str(self.download_engine.engine_dir / "extension" / "chromium"),
            "firefoxExtDir": str(self.download_engine.engine_dir / "extension" / "firefox"),
            "browsers": {},
        }
        self._update_state: dict[str, Any] = {
            "status": "idle",  # idle | checking | upToDate | available | downloading | installing | error
            "currentVersion": __version__,
            "latestVersion": "",
            "releaseNotes": "",
            "downloadUrl": "",
            "assetName": "",
            "assetSize": 0,
            "releasePageUrl": "",
            "progress": 0,
            "downloadedBytes": 0,
            "totalBytes": 0,
            "error": "",
            "dismissed": False,
        }

        self.wheel = WheelOverlay(catalog)
        self.wheel.item_activated.connect(self.handle_wheel_action)
        self.shelf = FloatShelf(theme=self.settings.value.resolved_theme())
        self.shelf.open_wheel_requested.connect(self._open_wheel_for_files)

        # Single-piece frameless Windows 11 desktop shell (rounded corners via DWM)
        self.setWindowTitle("Muta")
        self.setWindowIcon(make_app_icon())
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(680, 760)
        self.setMinimumSize(580, 640)
        self.setAcceptDrops(True)

        self._server = _LocalDistServer(_frontend_dist_dir())

        central = QWidget(self)
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.web = QWebEngineView(central)
        self.web.page().setBackgroundColor(QColor("#0b0f17"))
        self.channel = QWebChannel(self.web.page())
        self.bridge = PeraBridge(self)
        self.channel.registerObject("bridge", self.bridge)
        self.web.page().setWebChannel(self.channel)
        self.web.setUrl(QUrl(self._server.url))
        lay.addWidget(self.web)
        self.setCentralWidget(central)

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

        self._engine_poll_ready.connect(self._on_engine_poll)
        self._engine_status_ready.connect(self._on_engine_started)
        self._browser_status_ready.connect(self._on_browser_status)
        self._async_status.connect(self.set_status)
        self._update_state_ready.connect(self._on_update_state)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1200)
        self._poll_timer.timeout.connect(self._tick_poll)

        self._bind_shortcuts()
        self.apply_theme(self.settings.value.resolved_theme())

        if self._enable_sidecar and self.download_engine.is_available:
            self._start_engine_async()
            self.refresh_browser_status_async()
            self._poll_timer.start()

        if self._enable_sidecar and self.settings.value.auto_check_updates:
            QTimer.singleShot(4500, lambda: self.check_for_updates_async(silent=True))

    # ----- Lifecycle & Native Window Helpers -----

    def _start_engine_async(self) -> None:
        v = self.settings.value
        save_dir = v.web_download_dir
        conns = v.download_connections
        auto_cat = v.auto_categorize_downloads

        def _boot() -> None:
            ok = self.download_engine.start(
                default_download_dir=save_dir,
                default_connections=conns,
                auto_categorize=auto_cat,
                timeout=15.0,
            )
            self._engine_status_ready.emit(ok, self.download_engine.last_error)

        threading.Thread(target=_boot, daemon=True, name="engine-boot").start()

    def _on_engine_started(self, ok: bool, err: str) -> None:
        self._engine_starting = False
        self._engine_ready = ok
        self._engine_error = err
        if ok:
            self._apply_effective_speed_limit_async(force=True)
            self._tick_poll()
        else:
            self._status_text = f"İndirme motoru başlatılamadı: {err}"
        self.push_state()

    def refresh_browser_status_async(self) -> None:
        def _run() -> None:
            st = self.download_engine.browser_integration_status()
            self._browser_status_ready.emit(st)

        threading.Thread(target=_run, daemon=True, name="engine-browser-status").start()

    def _on_browser_status(self, status: object) -> None:
        if isinstance(status, dict):
            self._browser_status = status
            self.push_state()

    def effective_speed_limit_bps(self) -> int:
        v = self.settings.value
        if v.game_mode_enabled and self._active_game:
            return max(1, int(v.game_mode_limit_mbps)) * 1024 * 1024
        if v.speed_limit_mbps > 0:
            return int(v.speed_limit_mbps) * 1024 * 1024
        return 0

    def _apply_effective_speed_limit_async(self, force: bool = False) -> None:
        if not self._engine_ready:
            return
        target = self.effective_speed_limit_bps()
        if not force and self._last_applied_limit_bps == target:
            return
        self._last_applied_limit_bps = target

        def _send() -> None:
            try:
                self.download_engine.set_speed_limit(target)
            except Exception:
                pass

        threading.Thread(target=_send, daemon=True, name="engine-limit").start()

    def _tick_poll(self) -> None:
        if not self._engine_ready or self._poll_in_flight:
            return
        self._poll_in_flight = True
        now = time.monotonic()
        check_game = (now - self._last_game_check) >= 4.0
        if check_game:
            self._last_game_check = now
        game_enabled = self.settings.value.game_mode_enabled
        extra_apps = list(self.settings.value.excluded_apps)

        def _poll() -> None:
            payload: dict[str, Any] = {"ok": False, "downloads": [], "game": self._active_game, "gameChecked": False}
            if check_game:
                payload["gameChecked"] = True
                payload["game"] = detect_running_game(extra_apps) if game_enabled else None
            try:
                payload["downloads"] = self.download_engine.list_downloads(status="all", limit=200)
                payload["ok"] = True
            except Exception as exc:
                payload["error"] = str(exc)
            self._engine_poll_ready.emit(payload)

        threading.Thread(target=_poll, daemon=True, name="engine-poll").start()

    def _on_engine_poll(self, payload: object) -> None:
        self._poll_in_flight = False
        if not isinstance(payload, dict):
            return

        changed = False
        if payload.get("gameChecked"):
            new_game = payload.get("game")
            if new_game != self._active_game:
                self._active_game = new_game
                self._apply_effective_speed_limit_async(force=True)
                changed = True

        if payload.get("ok"):
            items = list(payload.get("downloads") or [])
            if items != self._engine_downloads:
                self._engine_downloads = items
                changed = True
            self._detect_completions(items)

        if changed:
            self.push_state()

    def _detect_completions(self, items: list[dict[str, Any]]) -> None:
        newly_done: list[dict[str, Any]] = []
        first_snapshot = not self._prev_engine_statuses
        for it in items:
            iid = str(it.get("id") or "")
            if not iid:
                continue
            status = str(it.get("status") or "")
            prev = self._prev_engine_statuses.get(iid)
            self._prev_engine_statuses[iid] = status
            if not first_snapshot and prev and prev != "completed" and status == "completed":
                newly_done.append(it)

        if not newly_done:
            return

        for it in newly_done:
            fpath_raw = str(it.get("path") or "")
            fpath = Path(fpath_raw) if fpath_raw else None
            if fpath and fpath.exists():
                self.library.add("İndirme", [str(it.get("url") or "")], [fpath])
                if self.settings.value.auto_extract_zip and fpath.suffix.lower() == ".zip":
                    threading.Thread(
                        target=self._safe_auto_extract,
                        args=(fpath,),
                        daemon=True,
                        name="muta-autounzip",
                    ).start()

        self._maybe_trigger_post_action(items)

    def _safe_auto_extract(self, zip_path: Path) -> None:
        try:
            target = ArchiveEngine.extract(zip_path, zip_path.parent)
            self._async_status.emit(f"ZIP çıkarıldı: {target.name}")
        except Exception as exc:
            self._async_status.emit(f"ZIP çıkarılamadı ({zip_path.name}): {exc}")

    def _maybe_trigger_post_action(self, items: list[dict[str, Any]]) -> None:
        action = self.settings.value.post_download_action
        if action not in ("sleep", "shutdown"):
            return
        active_states = {"connecting", "downloading", "retrying", "processing", "queued"}
        if any(str(i.get("status") or "") in active_states for i in items):
            return
        self.settings.value.post_download_action = "none"
        self.settings.save()
        if sys.platform != "win32":
            return
        try:
            if action == "sleep":
                subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            elif action == "shutdown":
                subprocess.Popen(["shutdown", "/s", "/t", "60"])
        except Exception:
            pass

    def open_settings_window(self) -> None:
        self._active_tab = "settings"
        self.bring_to_front()
        self.push_state()

    def set_active_tab(self, tab_id: str) -> None:
        normalized = "downloads" if tab_id == "web" else tab_id
        if normalized in ("downloads", "bench", "library", "settings"):
            self._active_tab = normalized
            self.push_state()

    def _cleanup_temp_drag_dirs(self, max_age_sec: float = 3600.0) -> None:
        tmp_root = Path(tempfile.gettempdir())
        now = time.time()
        for name in ("Muta_DragOut", "Muta_MediaDragOut", "Muta_PdfDragOut", "Muta_Clipboard"):
            d = tmp_root / name
            if not d.is_dir():
                continue
            try:
                if max_age_sec <= 0.0:
                    shutil.rmtree(d, ignore_errors=True)
                    continue
                for child in d.iterdir():
                    try:
                        age = now - child.stat().st_mtime
                        if age >= max_age_sec:
                            if child.is_dir():
                                shutil.rmtree(child, ignore_errors=True)
                            else:
                                child.unlink(missing_ok=True)
                    except Exception:
                        pass
            except Exception:
                pass

    def close_all_aux(self) -> None:
        self._poll_timer.stop()
        self.wheel.hide()
        self.shelf.hide()
        self.download_engine.stop()
        self._cleanup_temp_drag_dirs(max_age_sec=0.0)

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def eventFilter(self, watched, event) -> bool:
        etype = event.type()
        if etype in (QEvent.Type.DragEnter, QEvent.Type.Drop):
            if isinstance(watched, QWidget) and (watched is self or self.isAncestorOf(watched)):
                mime = event.mimeData()
                if mime is not None and mime.hasUrls():
                    local_paths = [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile() and u.toLocalFile()]
                    if local_paths:
                        if etype == QEvent.Type.DragEnter:
                            event.acceptProposedAction()
                            return True
                        if etype == QEvent.Type.Drop:
                            event.acceptProposedAction()
                            self.add_files(local_paths)
                            return True
        return super().eventFilter(watched, event)

    def closeEvent(self, event) -> None:
        if self.settings.value.keep_in_tray:
            event.ignore()
            self.hide()
            return
        self.close_all_aux()
        self._server.stop()
        super().closeEvent(event)

    def _bind_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.choose_files)
        QShortcut(QKeySequence("Ctrl+V"), self, activated=self.paste_from_clipboard)
        QShortcut(QKeySequence("Ctrl+Space"), self, activated=lambda: self.open_wheel_for_selected("tools"))

    def apply_theme(self, theme: str) -> None:
        resolved = self.settings.value.resolved_theme() if not theme else theme
        qt_theme = "light" if resolved == "light" else "dark"
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet(resolved))
        _set_dwm_window_style(int(self.winId()), qt_theme == "dark")
        from muta.ui.theme import build_dialog_stylesheet, get_palette

        self.web.page().setBackgroundColor(QColor(get_palette(resolved)["bg"]))
        if hasattr(self, "shelf") and self.shelf is not None:
            self.shelf.apply_theme(resolved)
        for dlg in list(getattr(self, "_open_dialogs", [])):
            try:
                if hasattr(dlg, "apply_theme"):
                    dlg.apply_theme(resolved)
                else:
                    dlg.setStyleSheet(build_dialog_stylesheet(resolved))
                if isinstance(dlg, PhotoStudioDialog):
                    ws = self.settings.value.photo_studio_window_size
                    if getattr(dlg, "_window_size", None) != ws:
                        dlg.apply_window_size(ws)
                elif isinstance(dlg, MediaTrimDialog):
                    ws = self.settings.value.video_studio_window_size
                    if getattr(dlg, "_window_size", None) != ws:
                        dlg.apply_window_size(ws)
            except Exception:
                pass
        v = self.settings.value
        self.wheel.set_accent_rgb(v.accent_rgb())
        self.wheel.set_chords(v.chord_convert, v.chord_tools, v.chord_actions)
        self.wheel.set_hold_to_keep(getattr(v, "wheel_hold_to_keep", False))

    # ----- Snapshot State -----

    def _preview_data_url(self, p: Path) -> str:
        if not p.is_file() or not self.settings.value.show_live_preview:
            return ""
        try:
            mtime = int(p.stat().st_mtime)
        except Exception:
            return ""
        key = (str(p), mtime)
        if key in self._preview_cache:
            return self._preview_cache[key]
        cat = file_category(p)
        data_url = ""
        try:
            import base64
            import io

            if cat == "image":
                from PIL import Image, ImageOps

                with Image.open(p) as raw:
                    im = ImageOps.exif_transpose(raw)
                    im.thumbnail((320, 320), Image.Resampling.LANCZOS)
                    if im.mode not in ("RGB", "RGBA"):
                        im = im.convert("RGB")
                    buf = io.BytesIO()
                    fmt = "PNG" if im.mode == "RGBA" else "JPEG"
                    im.save(buf, format=fmt, quality=78)
                    mime = "image/png" if fmt == "PNG" else "image/jpeg"
                    data_url = f"data:{mime};base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"
            elif cat == "pdf":
                import pymupdf

                doc = pymupdf.open(str(p))
                try:
                    if len(doc) > 0:
                        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(0.55, 0.55), alpha=False)
                        raw_png = pix.tobytes("png")
                        data_url = f"data:image/png;base64,{base64.b64encode(raw_png).decode('ascii')}"
                finally:
                    doc.close()
            elif cat == "video":
                ff = self.toolchain.status().get("ffmpeg")
                if ff and ff.available and ff.path:
                    kw: dict[str, Any] = {
                        "stdout": subprocess.PIPE,
                        "stderr": subprocess.DEVNULL,
                        "stdin": subprocess.DEVNULL,
                    }
                    if sys.platform == "win32":
                        kw["creationflags"] = subprocess.CREATE_NO_WINDOW
                    proc = subprocess.run(
                        [
                            str(ff.path),
                            "-hide_banner",
                            "-loglevel",
                            "error",
                            "-ss",
                            "0.5",
                            "-i",
                            str(p),
                            "-frames:v",
                            "1",
                            "-vf",
                            "scale=320:-1",
                            "-f",
                            "image2pipe",
                            "-vcodec",
                            "mjpeg",
                            "-",
                        ],
                        timeout=4,
                        **kw,
                    )
                    if proc.returncode == 0 and proc.stdout:
                        data_url = f"data:image/jpeg;base64,{base64.b64encode(proc.stdout).decode('ascii')}"
        except Exception:
            data_url = ""
        if len(self._preview_cache) > 40:
            self._preview_cache.clear()
        self._preview_cache[key] = data_url
        return data_url

    def snapshot_json(self) -> str:
        file_dtos = []
        for p in self._files:
            if p.exists():
                cat = file_category(p)
                page_count = 0
                if cat == "pdf" and p.is_file():
                    try:
                        import pymupdf

                        with pymupdf.open(str(p)) as doc:
                            page_count = len(doc)
                    except Exception:
                        page_count = 0
                file_dtos.append({
                    "path": str(p),
                    "name": p.name,
                    "ext": file_ext(p),
                    "folder": p.parent.name or str(p.parent),
                    "sizeText": _fmt_size(p.stat().st_size) if p.is_file() else "Klasör",
                    "category": cat,
                    "previewDataUrl": self._preview_data_url(p),
                    "pageCount": page_count,
                })

        if self._files:
            targets = self.catalog.conversion_targets(self._files)
            tools = [{"id": tid, "label": lbl} for tid, lbl in self.catalog.available_tools(self._files)]
        else:
            targets = []
            tools = []

        tc_list = [
            {"name": k, "available": v.available, "path": str(v.path) if v.path else ""}
            for k, v in self.toolchain.status().items()
        ]
        tc_list.append({
            "name": "muta-engine",
            "available": self.download_engine.is_available,
            "path": str(self.download_engine.engine_exe) if self.download_engine.is_available else "",
        })

        total_speed = sum(
            int(it.get("speed") or 0)
            for it in self._engine_downloads
            if str(it.get("status") or "") in ("downloading", "connecting", "retrying", "processing")
        )
        merged_downloads = list(self._local_downloads) + list(self._engine_downloads)
        active_count = sum(
            1
            for it in merged_downloads
            if str(it.get("status") or "") in ("downloading", "connecting", "retrying", "processing", "queued")
        )

        s_dict = asdict(self.settings.value)
        s_dict["resolved_theme"] = self.settings.value.resolved_theme()

        payload = {
            "version": __version__,
            "files": file_dtos,
            "convertTargets": targets,
            "availableTools": tools,
            "fileActions": self.catalog.file_actions,
            "conversionMatrix": self.catalog.conversion_matrix,
            "library": [asdict(e) for e in self.library.entries],
            "toolchain": tc_list,
            "settings": s_dict,
            "busy": self._busy,
            "activeJobs": list(self._active_jobs),
            "statusText": self._status_text,
            "activeTab": self._active_tab,
            "webProbe": self._web_probe,
            "webDownload": {
                "active": self._web_download_active,
                "label": self._web_download_label,
            },
            "engine": {
                "available": self.download_engine.is_available,
                "starting": self._engine_starting,
                "ready": self._engine_ready,
                "error": self._engine_error,
                "downloads": merged_downloads,
                "totalSpeedBps": total_speed,
                "activeCount": active_count,
                "activeGame": self._active_game,
                "effectiveLimitBps": self.effective_speed_limit_bps(),
            },
            "hf": {
                "loading": self._hf_loading,
                "error": self._hf_error,
                "repo": self._hf_repo,
            },
            "browserBridge": self._browser_status,
            "shaResult": self._sha_result,
            "lastResult": self._last_result,
            "update": self._update_state,
        }
        return json.dumps(payload, ensure_ascii=False)

    def push_state(self) -> None:
        self.bridge.stateChanged.emit(self.snapshot_json())

    def set_status(self, text: str) -> None:
        self._status_text = text
        self.push_state()

    def _sync_engine_settings_async(self) -> None:
        v = self.settings.value
        save_dir = v.web_download_dir
        conns = v.download_connections
        auto_cat = v.auto_categorize_downloads

        def _sync() -> None:
            ok = self.download_engine.update_settings(
                default_download_dir=save_dir,
                default_connections=conns,
                auto_categorize=auto_cat,
                restart_if_running=True,
            )
            if ok:
                self._apply_effective_speed_limit_async(force=True)
            else:
                self._async_status.emit(self.download_engine.last_error or "İndirme ayarları güncellenemedi.")

        threading.Thread(target=_sync, daemon=True, name="engine-sync-settings").start()

    def apply_settings_json(self, raw_json: str) -> None:
        data = json.loads(raw_json)
        v = self.settings.value
        valid_fields = {f.name for f in fields(v)}
        old_engine_cfg = (v.web_download_dir, v.download_connections, v.auto_categorize_downloads)
        old_wheel = v.global_wheel_enabled
        old_ctx = v.context_menu_enabled
        old_hotkey = v.wheel_toggle_hotkey
        for key, val in data.items():
            if key in valid_fields:
                setattr(v, key, val)
        set_windows_autostart(v.launch_at_login)
        if bool(v.context_menu_enabled) != bool(old_ctx):
            set_windows_context_menu(bool(v.context_menu_enabled))
        self.settings.save()
        self.apply_theme(v.resolved_theme())
        if v.global_wheel_enabled != old_wheel:
            self.wheel_enabled_changed.emit(bool(v.global_wheel_enabled))
        if v.wheel_toggle_hotkey != old_hotkey:
            self.hotkey_changed.emit(str(v.wheel_toggle_hotkey or ""))
        if (
            (v.web_download_dir, v.download_connections, v.auto_categorize_downloads) != old_engine_cfg
            and self._enable_sidecar
            and self.download_engine.is_available
        ):
            self._sync_engine_settings_async()
        else:
            self._apply_effective_speed_limit_async(force=True)
        app = QApplication.instance()
        if app is not None:
            app.setQuitOnLastWindowClosed(not v.keep_in_tray)
        self._status_text = "Ayarlar kaydedildi."
        self.push_state()

    # ----- Smart Download & Engine Actions -----

    def submit_smart_url(self, raw_url: str) -> None:
        u = (raw_url or "").strip()
        if not u:
            self.set_status("Önce bir bağlantı yapıştırın.")
            return

        now = time.monotonic()
        if u == self._last_submitted_url and (now - self._last_submitted_at) < 1.5:
            return
        self._last_submitted_url = u
        self._last_submitted_at = now

        # 1. Hugging Face Repo or direct HF file
        hf = parse_hf_input(u)
        if hf is not None:
            if hf["type"] == "repo":
                self._inspect_hf_async(hf["owner"], hf["repo"], hf["kind"], hf["revision"])
                return
            u = hf["url"]

        # 2. Social media carousel/photo/video picker (Instagram, TikTok, X, Pinterest, Reddit)
        if u.lower().startswith(("http://", "https://")):
            platform, _label = detect_social_platform(u)
            if platform in _SOCIAL_PLATFORMS:
                self._hf_repo = None
                self._hf_error = ""
                self.probe_web_media(u)
                return

        # 3. Direct HTTP/FTP/YouTube/Magnet/.torrent -> Muta 32x Engine!
        if not u.lower().startswith(("http://", "https://", "ftp://", "ftps://", "magnet:")) and not Path(u).is_file():
            self.set_status("Geçerli bir http, https, magnet, Hugging Face veya .torrent bağlantısı girin.")
            return

        self.add_engine_urls([u])

    def _inspect_hf_async(self, owner: str, repo: str, kind: str, revision: str) -> None:
        self._hf_loading = True
        self._hf_error = ""
        self._hf_repo = None
        self._web_probe = {**self._web_probe, "items": [], "errorTitle": "", "errorMessage": ""}
        self._status_text = f"Hugging Face deposu taranıyor: {owner}/{repo}…"
        self.push_state()
        token = self.settings.value.hf_token

        worker = _JobWorker(lambda: inspect_hf_repo(owner, repo, kind=kind, revision=revision, token=token), self)

        def _ok(data: dict[str, Any]) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self._hf_loading = False
            self._hf_repo = data
            self._status_text = f"Hugging Face: {data['totalFiles']} dosya listelendi."
            self.push_state()

        def _fail(err: str) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self._hf_loading = False
            self._hf_error = err
            self._status_text = f"Hugging Face hatası: {err}"
            self.push_state()

        worker.finished_ok.connect(_ok)
        worker.failed.connect(_fail)
        self._workers.append(worker)
        worker.start()

    def clear_hf_repo(self) -> None:
        self._hf_repo = None
        self._hf_error = ""
        self._hf_loading = False
        self.push_state()

    def clear_web_probe(self) -> None:
        self._web_probe = {
            "loading": False,
            "text": "",
            "url": "",
            "platform": "",
            "platformLabel": "",
            "suggestedMode": "photos",
            "availableModes": [],
            "availableHeights": [],
            "photoCount": 0,
            "hasVideo": False,
            "items": [],
            "probeSeq": 0,
        }
        self.push_state()

    def download_hf_files(self, urls: list[str], subfolder: str) -> None:
        clean = [u.strip() for u in urls if u.strip()]
        if not clean:
            self.set_status("İndirmek için en az bir dosya seçin.")
            return
        base = Path(self.settings.value.web_download_dir) / "Models" / (subfolder or "model")
        base.mkdir(parents=True, exist_ok=True)
        self.add_engine_urls(clean, folder=str(base))
        self._hf_repo = None
        self.push_state()

    def add_engine_urls(self, urls: list[str], folder: str | None = None) -> None:
        clean = [u.strip() for u in urls if u.strip()]
        if not clean:
            return
        dest = folder or self.settings.value.web_download_dir
        Path(dest).mkdir(parents=True, exist_ok=True)

        if not self._engine_ready:
            self.set_status("İndirme motoru henüz hazır değil, birkaç saniye sonra tekrar deneyin.")
            return

        self._status_text = f"{len(clean)} bağlantı hızlı indiriciye ekleniyor…"
        self.push_state()

        worker = _JobWorker(lambda: self.download_engine.add_urls(clean, folder=dest), self)

        def _ok(added: list[dict[str, Any]]) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self._status_text = f"{len(added)} indirme başlatıldı."
            self._tick_poll()
            self.push_state()

        def _fail(err: str) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self._status_text = f"İndirme eklenemedi: {err}"
            self.push_state()

        worker.finished_ok.connect(_ok)
        worker.failed.connect(_fail)
        self._workers.append(worker)
        worker.start()

    def run_engine_action(self, action: str, ids: list[str]) -> None:
        if not self._engine_ready:
            return

        def _do() -> Any:
            if action == "pause":
                return self.download_engine.pause(ids=ids)
            if action == "resume":
                return self.download_engine.resume(ids=ids)
            if action == "remove":
                return self.download_engine.remove(ids=ids)
            if action == "pause_all":
                return self.download_engine.pause(all_items=True)
            if action == "resume_all":
                return self.download_engine.resume(all_items=True)
            raise ValueError(f"Bilinmeyen işlem: {action}")

        worker = _JobWorker(_do, self)

        def _done(_res: object) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self._tick_poll()

        def _fail(err: str) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self.set_status(f"İşlem hatası: {err}")

        worker.finished_ok.connect(_done)
        worker.failed.connect(_fail)
        self._workers.append(worker)
        worker.start()

    def set_speed_limit_mbps(self, mbps: int) -> None:
        self.settings.value.speed_limit_mbps = max(0, int(mbps))
        self.settings.save()
        self._apply_effective_speed_limit_async(force=True)
        label = "Sınırsız" if mbps <= 0 else f"{mbps} MB/sn"
        self._status_text = f"Hız sınırı: {label}"
        self.push_state()

    def toggle_game_mode(self, enabled: bool) -> None:
        self.settings.value.game_mode_enabled = bool(enabled)
        self.settings.save()
        if not enabled:
            self._active_game = None
        else:
            self._active_game = detect_running_game(self.settings.value.excluded_apps)
        self._apply_effective_speed_limit_async(force=True)
        self.push_state()

    def verify_file_sha256(self, path_str: str, expected: str) -> None:
        p = Path(path_str)
        self._status_text = f"SHA-256 hesaplanıyor: {p.name}…"
        self.push_state()
        worker = _JobWorker(lambda: verify_sha256(p, expected), self)

        def _ok(res: dict[str, Any]) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self._sha_result = res
            if res.get("matched") is True:
                self._status_text = f"SHA-256 doğrulandı (eşleşti): {p.name}"
            elif res.get("matched") is False:
                self._status_text = f"SHA-256 uyuşmadı: {p.name}"
            else:
                self._status_text = f"SHA-256 hazır: {p.name}"
            self.push_state()

        def _fail(err: str) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self.set_status(f"SHA-256 hatası: {err}")

        worker.finished_ok.connect(_ok)
        worker.failed.connect(_fail)
        self._workers.append(worker)
        worker.start()

    def repair_browser_bridge(self) -> None:
        worker = _JobWorker(self.download_engine.repair_browser_integration, self)

        def _ok(_res: object) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self._status_text = "Tarayıcı köprüsü kaydedildi / onarıldı."
            self.refresh_browser_status_async()
            self.push_state()

        def _fail(err: str) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self.set_status(f"Köprü onarılamadı: {err}")

        worker.finished_ok.connect(_ok)
        worker.failed.connect(_fail)
        self._workers.append(worker)
        worker.start()

    def open_extension_folder(self, browser: str) -> None:
        sub = "firefox" if browser.lower() == "firefox" else "chromium"
        folder = self.download_engine.engine_dir / "extension" / sub
        if folder.is_dir():
            os.startfile(str(folder))  # type: ignore[attr-defined]
            self.set_status(f"{sub.capitalize()} eklenti klasörü açıldı.")
        else:
            self.set_status("Eklenti klasörü bulunamadı.")

    # ----- Workbench (File Tools & Conversions) -----

    def choose_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Dosya Seç")
        if files:
            self.add_files([Path(f) for f in files])

    def add_files(self, paths: list[Path]) -> None:
        existing = {str(p) for p in self._files}
        added = 0
        for p in paths:
            if p.exists() and str(p) not in existing:
                self._files.append(p)
                existing.add(str(p))
                added += 1
        if added:
            self._active_tab = "bench"
            self._status_text = f"{added} dosya tezgâha eklendi."
            self.push_state()

    def remove_file(self, path_str: str) -> None:
        self._files = [p for p in self._files if str(p) != path_str]
        self.push_state()

    def clear_files(self) -> None:
        self._files.clear()
        self._status_text = "Tezgâh temizlendi."
        self.push_state()

    def selected_files(self) -> list[Path]:
        return list(self._files)

    def paste_from_clipboard(self) -> None:
        cb = QApplication.clipboard()
        mime = cb.mimeData()
        if mime.hasUrls():
            files = [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()]
            if files:
                self.add_files(files)
                return
        if mime.hasImage():
            img = cb.image()
            if not img.isNull():
                tmp_dir = Path(tempfile.gettempdir()) / "Muta_Clipboard"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                out = tmp_dir / f"Clipboard_{stamp}.png"
                img.save(str(out), "PNG", 1)
                self.add_files([out])
                return
        text = cb.text().strip()
        if text.startswith(("http://", "https://", "magnet:", "hf:")):
            self._active_tab = "bench"
            self.push_state()
            self.submit_smart_url(text)
        elif text:
            tmp_dir = Path(tempfile.gettempdir()) / "Muta_Clipboard"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            out = tmp_dir / f"Clipboard_{stamp}.txt"
            out.write_text(text, encoding="utf-8")
            self.add_files([out])

    def open_wheel_for_selected(self, mode: str = "tools") -> None:
        if not self._files:
            self.set_status("Çark için önce en az bir dosya bırakın veya ekleyin.")
            return
        center = self.frameGeometry().center()
        v = self.settings.value
        self.wheel.open_at(
            center.x(),
            center.y(),
            mode=mode,
            files=self._files,
            scale=v.wheel_scale,
            style=v.wheel_style,
            sound_feedback=v.sound_feedback,
            sound_volume=v.sound_volume,
        )

    def _open_wheel_for_files(self, files: list[Path], mode: str = "tools") -> None:
        pos = QCursor.pos()
        v = self.settings.value
        self.wheel.open_at(
            pos.x(),
            pos.y(),
            mode=mode,
            files=files,
            scale=v.wheel_scale,
            style=v.wheel_style,
            sound_feedback=v.sound_feedback,
            sound_volume=v.sound_volume,
        )

    def handle_wheel_action(self, action_type: str, item_id: str, payload: list) -> None:
        if action_type == "web":
            if payload:
                url = str(payload[0])
                self._active_tab = "bench"
                self.bring_to_front()
                if item_id in ("photos", "video", "audio", "thumbnail"):
                    self.start_web_download(url, item_id, None)
                else:
                    self.submit_smart_url(url)
            return
        files = [Path(p) for p in payload]
        if action_type == "convert":
            self.run_conversion(files, item_id)
        elif action_type == "tool":
            self.run_tool_interactive(item_id, files)
        elif action_type == "action":
            self._run_file_action(item_id, files)

    def _resolve_output_dir(self, files: list[Path]) -> Path | None:
        v = self.settings.value
        if v.output_mode == "custom" and v.custom_output_dir:
            p = Path(v.custom_output_dir)
            p.mkdir(parents=True, exist_ok=True)
            return p
        if v.output_mode == "ask":
            chosen = QFileDialog.getExistingDirectory(
                self, "Çıktı Klasörünü Seç", str(files[0].parent)
            )
            return Path(chosen) if chosen else None
        if files:
            try:
                clip_dir = (Path(tempfile.gettempdir()) / "Muta_Clipboard").resolve()
                first_resolved = files[0].resolve()
                if first_resolved == clip_dir or clip_dir in first_resolved.parents:
                    dl_dir = Path.home() / "Downloads"
                    dl_dir.mkdir(parents=True, exist_ok=True)
                    return dl_dir
            except Exception:
                pass
        return None

    def _run_file_action(self, action_id: str, files: list[Path]) -> None:
        if not files:
            return
        if action_id == "float":
            self.shelf.add_files(files)
            self.set_status(f"{len(files)} dosya üstte tutuluyor.")
        elif action_id == "copy":
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(p)) for p in files])
            QApplication.clipboard().setMimeData(mime)
            self.set_status(f"{len(files)} dosya panoya kopyalandı.")
        elif action_id == "move":
            dest = QFileDialog.getExistingDirectory(self, "Hedef Klasörü Seç", str(files[0].parent))
            if dest:
                dest_dir = Path(dest)
                moved_map: dict[str, Path] = {}
                moved_count = 0
                for p in files:
                    if not p.exists() or p.parent.resolve() == dest_dir.resolve():
                        continue
                    target = ExportTransaction._unique_target(dest_dir, p.name)
                    shutil.move(str(p), str(target))
                    moved_map[str(p)] = target
                    moved_count += 1
                if moved_map:
                    self._files = [moved_map.get(str(f), f) for f in self._files]
                self.set_status(f"{moved_count} dosya güvenli biçimde taşındı.")
        elif action_id == "copyPath":
            QApplication.clipboard().setText("\n".join(str(p) for p in files))
            self.set_status("Dosya yolu panoya kopyalandı.")
        elif action_id == "terminal":
            folder = str(files[0].parent)
            subprocess.Popen(["powershell.exe", "-NoExit"], cwd=folder)
            self.set_status(f"Terminal açıldı: {folder}")
        elif action_id == "print":
            try:
                os.startfile(str(files[0]), "print")  # type: ignore[attr-defined]
                self.set_status(f"Yazdırma penceresi açıldı: {files[0].name}")
            except Exception as exc:
                self.set_status(f"Yazdırılamadı: {exc}")
        elif action_id == "share":
            dlg = ShareDialog(files, parent=None, theme=self.settings.value.resolved_theme())
            self._open_tool_dialog(dlg)
            self.set_status("Paylaşım seçenekleri açıldı.")
        elif action_id == "share_clipboard":
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(p)) for p in files if p.exists()])
            QApplication.clipboard().setMimeData(mime)
            self.set_status(f"{len(files)} dosya panoya kopyalandı (WhatsApp / Discord'da Ctrl+V).")
        elif action_id == "share_print":
            if files and sys.platform == "win32":
                try:
                    os.startfile(str(files[0]), "print")  # type: ignore[attr-defined]
                    self.set_status(f"Yazdırma penceresi açıldı: {files[0].name}")
                except Exception as exc:
                    self.set_status(f"Yazdırılamadı: {exc}")
        elif action_id == "share_bluetooth":
            if files and sys.platform == "win32":
                try:
                    subprocess.Popen(["fsquirt.exe", "-send", str(files[0])])
                    self.set_status("Bluetooth gönderimi başlatıldı.")
                except Exception as exc:
                    self.set_status(f"Bluetooth başlatılamadı: {exc}")
        elif action_id == "share_email":
            import urllib.parse
            from PySide6.QtGui import QDesktopServices

            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(p)) for p in files if p.exists()])
            QApplication.clipboard().setMimeData(mime)
            name = files[0].name if files else "Dosya"
            subj = urllib.parse.quote(name)
            body = urllib.parse.quote(f"{name} panoya kopyalandı — Ctrl+V ile e-postaya ekleyebilirsin.")
            QDesktopServices.openUrl(QUrl(f"mailto:?subject={subj}&body={body}"))
            self.set_status("E-posta açıldı; dosya panoya kopyalandı.")
        elif action_id == "share_reveal":
            if files and sys.platform == "win32":
                try:
                    subprocess.Popen(["explorer.exe", f"/select,{os.path.normpath(str(files[0]))}"])
                    self.set_status(f"Klasörde gösterildi: {files[0].name}")
                except Exception as exc:
                    self.set_status(f"Klasör açılamadı: {exc}")

    def render_pdf_page_data_url(self, p: Path, page_index: int) -> str:
        if not p.is_file():
            return ""
        try:
            import base64
            import pymupdf

            with pymupdf.open(str(p)) as doc:
                if len(doc) == 0:
                    return ""
                idx = max(0, min(len(doc) - 1, page_index))
                pix = doc[idx].get_pixmap(matrix=pymupdf.Matrix(0.65, 0.65), alpha=False)
                raw_png = pix.tobytes("png")
                return f"data:image/png;base64,{base64.b64encode(raw_png).decode('ascii')}"
        except Exception:
            return ""

    def start_native_file_drag(self, src: Path, target_format: str) -> None:
        if not src.exists():
            return
        drag_path = src
        if target_format and src.is_file():
            drag_dir = Path(tempfile.gettempdir()) / "Muta_DragOut"
            drag_dir.mkdir(parents=True, exist_ok=True)
            v = self.settings.value
            q = v.webp_quality if target_format == "webp" else v.image_quality
            result_box: dict[str, Any] = {"res": None, "err": None, "done": False}

            def _convert_bg() -> None:
                try:
                    result_box["res"] = self.router.convert(
                        [src],
                        target_format,
                        output_dir=drag_dir,
                        quality=q,
                        keep_metadata=v.keep_metadata,
                        video_crf=v.video_crf,
                        audio_bitrate=v.audio_bitrate,
                    )
                except Exception as exc:
                    result_box["err"] = exc
                finally:
                    result_box["done"] = True

            self.set_status(f"Sürükleme için {target_format.upper()} hazırlanıyor…")
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            worker = threading.Thread(target=_convert_bg, daemon=True)
            worker.start()
            try:
                while not result_box["done"]:
                    QApplication.processEvents()
                    time.sleep(0.02)
            finally:
                QApplication.restoreOverrideCursor()

            if result_box["err"] is not None:
                self.set_status(f"Sürükleme için dönüştürülemedi: {result_box['err']}")
                return
            res = result_box["res"]
            if res and res.outputs:
                drag_path = res.outputs[0]
                if drag_path.is_dir():
                    children = sorted(drag_path.iterdir())
                    if children:
                        drag_path = children[0]
        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(drag_path))])
        drag.setMimeData(mime)
        # Small clean file icon preview while dragging out
        try:
            from PySide6.QtGui import QPixmap
            from PySide6.QtWidgets import QFileIconProvider
            from PySide6.QtCore import QFileInfo, QPoint

            icon = QFileIconProvider().icon(QFileInfo(str(drag_path)))
            pix = icon.pixmap(48, 48)
            if not pix.isNull():
                drag.setPixmap(pix)
                drag.setHotSpot(QPoint(pix.width() // 2, pix.height() // 2))
        except Exception:
            pass
        drag.exec(Qt.DropAction.CopyAction)

    def run_conversion(self, files: list[Path], target_format: str) -> None:
        out_dir = self._resolve_output_dir(files)
        if self.settings.value.output_mode == "ask" and out_dir is None:
            return
        v = self.settings.value
        q = v.webp_quality if target_format == "webp" else v.image_quality
        self._start_worker(
            f"{len(files)} dosya {target_format.upper()} formatına dönüştürülüyor…",
            files,
            lambda: self.router.convert(
                files,
                target_format,
                output_dir=out_dir,
                quality=q,
                keep_metadata=v.keep_metadata,
                video_crf=v.video_crf,
                audio_bitrate=v.audio_bitrate,
            ),
        )

    def run_batch_convert(self, items: list[dict[str, Any]]) -> None:
        pairs: list[tuple[Path, str]] = []
        for it in items:
            raw_p = str(it.get("path") or "").strip()
            fmt = str(it.get("format") or "").strip().lower().lstrip(".")
            if raw_p and fmt and Path(raw_p).is_file():
                pairs.append((Path(raw_p), fmt))
        if not pairs:
            return
        files = [p for p, _ in pairs]
        out_dir = self._resolve_output_dir(files)
        if self.settings.value.output_mode == "ask" and out_dir is None:
            return
        v = self.settings.value

        def _do_batch() -> ConversionResult:
            all_outs: list[Path] = []
            for p, fmt in pairs:
                q = v.webp_quality if fmt == "webp" else v.image_quality
                res = self.router.convert(
                    [p],
                    fmt,
                    output_dir=out_dir,
                    quality=q,
                    keep_metadata=v.keep_metadata,
                    video_crf=v.video_crf,
                    audio_bitrate=v.audio_bitrate,
                )
                all_outs.extend(res.outputs)
            return ConversionResult(operation=f"Toplu Dönüştürme ({len(pairs)})", outputs=all_outs)

        self._start_worker(f"{len(pairs)} dosya kuyruktan işleniyor…", files, _do_batch)

    def run_recipe(self, recipe_id: str, files: list[Path]) -> None:
        out_dir = self._resolve_output_dir(files)
        if self.settings.value.output_mode == "ask" and out_dir is None:
            return
        v = self.settings.value

        if recipe_id == "png_compress":
            def _chain() -> ConversionResult:
                step1 = self.router.convert(files, "png", output_dir=out_dir, quality=v.image_quality, keep_metadata=v.keep_metadata)
                step2 = self.router.run_tool("compress", step1.outputs, output_dir=out_dir, options={"quality": 72, "preset": "small"})
                return ConversionResult(operation="PNG + Sıkıştır", outputs=step2.outputs)

            self._start_worker("PNG + Sıkıştır çalıştırılıyor…", files, _chain)
            return
        tool_map = {
            "nobg": "removeBackground",
            "upscale_2x": "upscaleImage",
            "ocr": "ocrImage",
            "discord_10mb": "compressDiscord10MB",
            "whatsapp_25mb": "compressWhatsapp25MB",
            "shorts_916": "cropVertical916",
            "zip_folder": "createArchive",
        }
        mapped = tool_map.get(recipe_id)
        if mapped:
            self._launch_tool_worker(mapped, files, {"quality": v.image_quality, "crf": v.video_crf})

    def _open_tool_dialog(self, dlg: QDialog, on_accepted=None) -> None:
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowType.Window)
        dlg.setWindowIcon(make_app_icon())
        self._open_dialogs.append(dlg)

        def _cleanup() -> None:
            if dlg in self._open_dialogs:
                self._open_dialogs.remove(dlg)
            dlg.deleteLater()

        if on_accepted is not None:
            dlg.accepted.connect(on_accepted)
        dlg.finished.connect(lambda _res: _cleanup())
        dlg.show()
        if getattr(dlg, "_window_size", "") == "fullscreen":
            dlg.showMaximized()
        dlg.raise_()
        dlg.activateWindow()
        if sys.platform == "win32":
            try:
                ctypes.windll.user32.SetForegroundWindow(int(dlg.winId()))
            except Exception:
                pass

    def _launch_tool_worker(self, tool_id: str, files: list[Path], options: dict) -> None:
        out_dir = self._resolve_output_dir(files)
        if self.settings.value.output_mode == "ask" and out_dir is None:
            return
        self._start_worker(
            f"{self.catalog.tool_label(tool_id)} çalıştırılıyor…",
            files,
            lambda: self.router.run_tool(tool_id, files, output_dir=out_dir, options=options),
        )

    def run_tool_interactive(self, tool_id: str, files: list[Path]) -> None:
        options: dict = {
            "quality": self.settings.value.image_quality,
            "crf": self.settings.value.video_crf,
        }
        if tool_id == "compress":
            if files and all(p.is_dir() for p in files):
                self._launch_tool_worker("createArchive", files, options)
                return
            dlg = CompressDialog(files, default_quality=self.settings.value.image_quality, parent=None)

            def _apply_compress() -> None:
                options.update({
                    "quality": dlg.quality,
                    "scale_percent": dlg.scale_percent,
                    "target_kb": dlg.target_kb,
                    "crf": dlg.crf,
                    "preset": dlg.preset,
                    "reduce_images": dlg.reduce_images,
                    "overwrite_original": dlg.overwrite_original,
                })
                self._launch_tool_worker(tool_id, files, options)

            self._open_tool_dialog(dlg, _apply_compress)
            return

        if tool_id == "removeMetadata":
            dlg = MetadataConfirmDialog(files, parent=None)
            self._open_tool_dialog(dlg, lambda: self._launch_tool_worker(tool_id, files, options))
            return

        if tool_id == "splitPDF":
            dlg = PdfSplitDialog(files[0], parent=None)

            def _apply_split() -> None:
                options["every_n"] = dlg.every_n
                options["ranges_spec"] = dlg.ranges_spec
                self._launch_tool_worker(tool_id, files, options)

            self._open_tool_dialog(dlg, _apply_split)
            return

        if tool_id == "organizePDF":
            dlg = PdfOrganizeDialog(files[0], parent=None, theme=self.settings.value.resolved_theme())

            def _apply_org() -> None:
                if dlg.result_page_specs:
                    options["page_specs"] = dlg.result_page_specs
                    self._launch_tool_worker(tool_id, files, options)

            self._open_tool_dialog(dlg, _apply_org)
            return

        if tool_id in ("editImage", "cropImage", "censorImage", "addBackground"):
            tab_map = {
                "cropImage": "crop",
                "editImage": "adjust",
                "censorImage": "bg",
                "addBackground": "bg",
            }
            dlg = PhotoStudioDialog(
                files[0],
                initial_tab=tab_map.get(tool_id, "crop"),
                parent=None,
                theme=self.settings.value.resolved_theme(),
                auto_censor=(tool_id == "censorImage"),
                window_size=self.settings.value.photo_studio_window_size,
            )

            def _apply_studio() -> None:
                if dlg.result_state is not None:
                    self._launch_tool_worker(
                        "photoStudio",
                        files,
                        {"state": dlg.result_state, "overwrite": dlg.result_overwrite},
                    )

            self._open_tool_dialog(dlg, _apply_studio)
            return

        if tool_id == "createQRCode":
            dlg = QrCreateDialog("", parent=None, theme=self.settings.value.resolved_theme())

            def _apply_qr() -> None:
                if dlg.result_text:
                    options["text"] = dlg.result_text
                    self._launch_tool_worker(tool_id, files, options)

            self._open_tool_dialog(dlg, _apply_qr)
            return

        if tool_id in ("trimVideo", "trimAudio", "cropVertical916", "compressDiscord10MB", "compressWhatsapp25MB"):
            try:
                dur = self.router.media.probe_duration(files[0])
            except Exception:
                dur = 30.0
            platform_map = {
                "cropVertical916": "shorts_916",
                "compressDiscord10MB": "discord_10mb",
                "compressWhatsapp25MB": "whatsapp_25mb",
            }
            p_mode = platform_map.get(tool_id, "")

            def _drag_export(start_s: float, end_s: float, _mode: str) -> Path | None:
                out_dir = Path(tempfile.gettempdir()) / "Muta_MediaDragOut"
                out_dir.mkdir(parents=True, exist_ok=True)
                res = self.router.run_tool(
                    tool_id,
                    [files[0]],
                    options={"start": start_s, "end": end_s},
                    output_dir=out_dir,
                )
                return res.outputs[0] if res.outputs else None

            dlg = MediaTrimDialog(
                files[0],
                dur,
                parent=None,
                trim_in_key=self.settings.value.trim_in_hotkey,
                trim_out_key=self.settings.value.trim_out_hotkey,
                theme=self.settings.value.resolved_theme(),
                platform_mode=p_mode,
                on_drag_export=_drag_export,
                window_size=self.settings.value.video_studio_window_size,
            )

            def _apply_trim() -> None:
                options["start"] = dlg.start_sec
                options["end"] = dlg.end_sec
                self._launch_tool_worker(tool_id, files, options)

            self._open_tool_dialog(dlg, _apply_trim)
            return

        if tool_id in ("protectPDF", "unlockPDF"):
            title = "PDF Şifrele" if tool_id == "protectPDF" else "PDF Kilidi Aç"
            prompt = "Yeni şifre girin:" if tool_id == "protectPDF" else "PDF şifresini girin:"
            pwd, ok = QInputDialog.getText(self, title, prompt, QLineEdit.EchoMode.Password)
            if not ok or not pwd:
                return
            options["password"] = pwd
            self._launch_tool_worker(tool_id, files, options)
            return

        if tool_id == "changeVideoSpeed":
            factor, ok = QInputDialog.getDouble(
                self, "Hız Değiştir", "Hız çarpanı (0.5 - 4.0):", 2.0, 0.5, 4.0, 2
            )
            if not ok:
                return
            options["factor"] = factor

        self._launch_tool_worker(tool_id, files, options)

    # ----- Social Media Probe & Download (gallery-dl + yt-dlp) -----

    def probe_web_media(self, url: str, cookies_override: str | None = None) -> None:
        u = url.strip()
        if not u.startswith(("http://", "https://")):
            self.set_status("Geçerli bir http:// veya https:// bağlantısı girin.")
            return
        self._web_probe = {
            **self._web_probe,
            "loading": True,
            "text": "Bağlantı ve indirilebilir öğeler taranıyor…",
            "url": u,
            "items": [],
            "availableModes": [],
            "availableHeights": [],
            "qualityOptions": [],
            "errorCode": "",
            "errorTitle": "",
            "errorMessage": "",
            "needsCookies": False,
            "rawError": "",
            "attempted": [],
        }
        self.push_state()
        cookies_browser = cookies_override if cookies_override in VALID_COOKIES else self.settings.value.web_cookies_browser
        worker = _JobWorker(lambda: self.router.web.probe_url(u, cookies_browser=cookies_browser), self)
        last_err: list[object] = [None]
        worker.failed_detail.connect(lambda d: last_err.__setitem__(0, d))
        worker.finished_ok.connect(lambda info: self._on_probe_ok(info, u, worker, cookies_override))
        worker.failed.connect(lambda err: self._on_probe_fail(err, u, worker, last_err[0]))
        self._workers.append(worker)
        worker.start()

    def _on_probe_ok(
        self,
        info: WebMediaProbe,
        url: str,
        worker: _JobWorker,
        cookies_override: str | None = None,
    ) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        if cookies_override in VALID_COOKIES and self.settings.value.web_cookies_browser != cookies_override:
            self.settings.value.web_cookies_browser = cookies_override
            self.settings.save()
        self._probe_seq += 1
        parts: list[str] = [info.platform_label, info.title]
        if info.uploader:
            parts.append(info.uploader)
        if info.photo_count > 0:
            parts.append(f"{info.photo_count} fotoğraf")
        if info.has_video:
            if info.duration_sec > 0:
                mins, secs = divmod(info.duration_sec, 60)
                parts.append(f"{mins}:{secs:02d}")
            heights = ", ".join(f"{h}p" for h in info.available_heights[:5]) or "Standart"
            parts.append(heights)
        self._web_probe = {
            "loading": False,
            "text": " · ".join(p for p in parts if p),
            "url": url,
            "platform": info.platform,
            "platformLabel": info.platform_label,
            "title": info.title,
            "uploader": info.uploader,
            "durationSec": info.duration_sec,
            "thumbnailUrl": info.thumbnail_url,
            "suggestedMode": info.suggested_mode,
            "availableModes": info.available_modes,
            "availableHeights": info.available_heights,
            "qualityOptions": info.quality_options,
            "photoCount": info.photo_count,
            "hasVideo": info.has_video,
            "items": info.items,
            "attempted": info.attempted,
            "errorCode": "",
            "errorTitle": "",
            "errorMessage": "",
            "needsCookies": False,
            "rawError": "",
            "probeSeq": self._probe_seq,
        }
        self.push_state()

    def _on_probe_fail(self, err: str, url: str, worker: _JobWorker, detail: object = None) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        if isinstance(detail, WebDownloadError):
            code = detail.code
            title = detail.title
            msg = detail.message
            needs_cookies = detail.needs_cookies
            raw_err = detail.raw_excerpt
            attempted = detail.attempted
        else:
            cls_info = classify_download_error(err)
            code = cls_info["code"]
            title = cls_info["title"]
            msg = cls_info["message"]
            needs_cookies = cls_info["needs_cookies"]
            raw_err = cls_info["raw_excerpt"] or err
            attempted = []
        if code == "cookie_locked" and self.settings.value.web_cookies_browser in ("chrome", "edge", "brave"):
            self.settings.value.web_cookies_browser = "none"
            self.settings.save()
        self._web_probe = {
            **self._web_probe,
            "loading": False,
            "text": msg,
            "url": url,
            "errorCode": code,
            "errorTitle": title,
            "errorMessage": msg,
            "needsCookies": needs_cookies,
            "rawError": raw_err,
            "attempted": attempted,
        }
        self.push_state()

    def open_web_download_from_clipboard(self) -> None:
        text = QApplication.clipboard().text().strip()
        self.bring_to_front()
        self._active_tab = "bench"
        if text.startswith(("http://", "https://", "magnet:", "hf:")):
            self._web_probe["url"] = text
            self.submit_smart_url(text)
            return
        self.push_state()

    @staticmethod
    def _safe_folder_name(title: str) -> str:
        import re

        cleaned = re.sub(r'[<>:"/\\|?*]+', " ", (title or "").strip())
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
        return cleaned[:60] if cleaned else "Toplu_Indirme"

    def start_web_download(
        self,
        url: str,
        mode: str,
        max_height: int | None,
        selected_items: list[int] | None = None,
    ) -> None:
        u = url.strip()
        if not u.startswith(("http://", "https://")):
            QMessageBox.warning(self, "Geçersiz Link", "Lütfen http:// veya https:// ile başlayan bir link girin.")
            return
        dest = Path(self.settings.value.web_download_dir)
        is_batch = bool(
            (selected_items and len(selected_items) > 1)
            or "list=" in u.lower()
            or "/playlist" in u.lower()
        )
        title = str(self._web_probe.get("title") or "").strip()
        if self.settings.value.batch_download_subfolder and is_batch:
            folder_name = self._safe_folder_name(title or "Toplu_Indirme")
            dest = dest / folder_name
            self._web_download_label = f"Toplu indiriliyor → {folder_name}\\"
        else:
            self._web_download_label = f"İndiriliyor: {title or 'Medya'}…"
        dest.mkdir(parents=True, exist_ok=True)
        cookies_browser = self.settings.value.web_cookies_browser
        self._web_download_active = True
        self._active_tab = "bench"
        self.push_state()
        self._start_worker(
            self._web_download_label,
            [u],
            lambda: self.router.download_web(
                u,
                dest,
                mode=mode,
                max_height=max_height,
                cookies_browser=cookies_browser,
                selected_items=selected_items,
            ),
            is_web=True,
        )

    def _tick_job_progress(self) -> None:
        running = [j for j in self._active_jobs if j.get("status") == "running"]
        if not running:
            self._job_progress_timer.stop()
            return
        now = time.monotonic()
        changed = False
        for j in running:
            elapsed = max(0.0, now - float(j.get("startedAtMono", now)))
            # Smooth asymptotic curve 5% -> 92% while ffmpeg/engine runs
            est = int(min(92, round(5 + 87 * (1.0 - (1.0 / (1.0 + elapsed * 0.22))))))
            if est > int(j.get("percent", 0)):
                j["percent"] = est
                changed = True
        if changed:
            self.push_state()

    def _finish_job_entry(self, job_id: str, ok: bool) -> None:
        for j in self._active_jobs:
            if j.get("id") == job_id:
                j["percent"] = 100 if ok else j.get("percent", 0)
                j["status"] = "done" if ok else "error"
                break
        self._busy = any(j.get("status") == "running" for j in self._active_jobs)
        self.push_state()

        def _cleanup() -> None:
            self._active_jobs = [j for j in self._active_jobs if j.get("id") != job_id]
            self.push_state()

        QTimer.singleShot(2500, _cleanup)

    def _start_worker(self, label: str, inputs: list[Path | str], fn, is_web: bool = False) -> None:
        self._job_seq += 1
        job_id = f"job-{self._job_seq}"
        if is_web:
            self._active_web_jobs += 1
            self._web_download_active = True
        self._active_jobs.insert(
            0,
            {
                "id": job_id,
                "label": label,
                "percent": 5,
                "status": "running",
                "startedAtMono": time.monotonic(),
            },
        )
        self._busy = True
        self._status_text = label
        if not self._job_progress_timer.isActive():
            self._job_progress_timer.start()
        self.push_state()

        worker = _JobWorker(fn, self)
        last_err: list[object] = [None]
        worker.failed_detail.connect(lambda d: last_err.__setitem__(0, d))
        worker.finished_ok.connect(
            lambda res: (
                self._finish_job_entry(job_id, True),
                self._on_job_done(inputs, res, worker, is_web=is_web),
            )
        )
        worker.failed.connect(
            lambda err: (
                self._finish_job_entry(job_id, False),
                self._on_job_failed(err, worker, last_err[0], is_web=is_web),
            )
        )
        self._workers.append(worker)
        worker.start()

    def _on_job_done(
        self,
        inputs: list[Path | str],
        res: ConversionResult,
        worker: _JobWorker,
        is_web: bool = False,
    ) -> None:
        self._busy = any(j.get("status") == "running" for j in self._active_jobs)
        if is_web:
            self._active_web_jobs = max(0, self._active_web_jobs - 1)
            self._web_download_active = self._active_web_jobs > 0
            if not self._web_download_active:
                self._web_download_label = ""
        if worker in self._workers:
            self._workers.remove(worker)
        op_label = self.catalog.tool_label(res.operation)
        self.library.add(op_label, inputs, res.outputs)
        if is_web and res.outputs:
            now_ts = time.time()
            for out_p in res.outputs:
                if out_p.exists():
                    sz = out_p.stat().st_size if out_p.is_file() else 0
                    self._local_downloads.insert(
                        0,
                        {
                            "id": f"web-{int(now_ts * 1000)}-{out_p.name}",
                            "fileName": out_p.name,
                            "url": str(inputs[0]) if inputs else "",
                            "kind": "social",
                            "status": "completed",
                            "percent": 100.0,
                            "downloaded": sz,
                            "size": sz,
                            "speed": 0,
                            "etaSeconds": 0,
                            "folder": str(out_p.parent),
                            "path": str(out_p),
                            "category": "media",
                            "addedAt": now_ts,
                        },
                    )
            self._local_downloads = self._local_downloads[:30]
            self.clear_web_probe()
        names = ", ".join(p.name for p in res.outputs[:3])
        self._status_text = f"Tamamlandı ({op_label}): {names}" if names else f"Tamamlandı ({op_label})"
        if res.outputs and res.outputs[0].exists():
            first_out = res.outputs[0]
            before_bytes = sum(
                Path(x).stat().st_size for x in inputs if isinstance(x, Path) and x.is_file()
            )
            after_bytes = sum(p.stat().st_size for p in res.outputs if p.is_file())
            self._last_result = {
                "id": f"res-{int(time.time() * 1000)}",
                "operation": op_label,
                "fileName": first_out.name,
                "beforeBytes": before_bytes,
                "afterBytes": after_bytes,
                "outputPath": str(first_out),
            }
        self.push_state()
        if res.operation == "readQRCode":
            dlg = QrResultDialog(
                res.qr_codes or [],
                res.outputs[0] if res.outputs else None,
                parent=None,
            )
            self._open_tool_dialog(dlg)

    def _on_job_failed(self, err: str, worker: _JobWorker, detail: object = None, is_web: bool = False) -> None:
        self._busy = any(j.get("status") == "running" for j in self._active_jobs)
        if is_web:
            self._active_web_jobs = max(0, self._active_web_jobs - 1)
            self._web_download_active = self._active_web_jobs > 0
            if not self._web_download_active:
                self._web_download_label = ""
        if worker in self._workers:
            self._workers.remove(worker)
        if isinstance(detail, WebDownloadError):
            self._web_probe = {
                **self._web_probe,
                "loading": False,
                "text": detail.message,
                "errorCode": detail.code,
                "errorTitle": detail.title,
                "errorMessage": detail.message,
                "needsCookies": detail.needs_cookies,
                "rawError": detail.raw_excerpt,
                "attempted": detail.attempted,
            }
            self._status_text = f"Hata: {detail.title}"
            self.push_state()
            return
        self._status_text = f"Hata: {err}"
        self.push_state()
        QMessageBox.critical(self, "İşlem Hatası", err)

    @staticmethod
    def _reveal_in_explorer(path: Path) -> None:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            os.startfile(str(path.parent))  # type: ignore[attr-defined]

    # ----- GitHub Releases Auto-Updater -----

    def _on_update_state(self, state: object) -> None:
        if not isinstance(state, dict):
            return
        self._update_state = state
        status = state.get("status")
        if status == "available":
            self._status_text = f"Yeni sürüm hazır: {state.get('latestVersion') or ''}"
        elif status == "upToDate":
            self._status_text = f"Muta güncel (v{__version__})."
        elif status == "downloading":
            pct = int(state.get("progress") or 0)
            self._status_text = f"Güncelleme indiriliyor... %{pct}"
        elif status == "installing":
            self._status_text = "Kurulum başlatılıyor, Muta kapanacak..."
            QTimer.singleShot(400, self.quit_requested.emit)
        elif status == "error" and state.get("error"):
            self._status_text = f"Güncelleme hatası: {state['error']}"
        self.push_state()

    def check_for_updates_async(self, silent: bool = False) -> None:
        cur_status = self._update_state.get("status")
        if cur_status in ("checking", "downloading", "installing"):
            return
        if not silent:
            self._update_state = {
                **self._update_state,
                "status": "checking",
                "error": "",
                "dismissed": False,
            }
            self._status_text = "Güncellemeler denetleniyor..."
            self.push_state()

        def _worker() -> None:
            res = check_for_updates(DEFAULT_GITHUB_REPO, __version__)
            if not res.ok:
                if silent:
                    return
                self._update_state_ready.emit({
                    **self._update_state,
                    "status": "error",
                    "error": res.error_message,
                })
                return
            if not res.update_available:
                if silent:
                    return
                self._update_state_ready.emit({
                    **self._update_state,
                    "status": "upToDate",
                    "latestVersion": res.latest_version,
                    "releasePageUrl": res.release_page_url,
                    "error": "",
                })
                return
            self._update_state_ready.emit({
                **self._update_state,
                "status": "available",
                "latestVersion": res.latest_version,
                "releaseNotes": res.release_notes,
                "downloadUrl": res.download_url,
                "assetName": res.asset_name,
                "assetSize": res.asset_size,
                "releasePageUrl": res.release_page_url,
                "progress": 0,
                "downloadedBytes": 0,
                "totalBytes": res.asset_size,
                "error": "",
                "dismissed": False,
            })

        threading.Thread(target=_worker, daemon=True, name="muta-update-check").start()

    def download_and_install_update_async(self) -> None:
        cur_status = self._update_state.get("status")
        if cur_status in ("downloading", "installing"):
            return
        dl_url = str(self._update_state.get("downloadUrl") or "")
        asset_name = str(self._update_state.get("assetName") or "MutaSetup.exe")
        if not dl_url:
            self.open_release_page()
            return

        base_state = {
            **self._update_state,
            "status": "downloading",
            "progress": 0,
            "downloadedBytes": 0,
            "error": "",
            "dismissed": False,
        }
        self._update_state = base_state
        self.push_state()

        def _worker() -> None:
            last_emit = [0.0, -1]

            def _on_progress(downloaded: int, total: int) -> None:
                pct = int((downloaded * 100) / total) if total > 0 else 0
                now = time.monotonic()
                if (pct - last_emit[1] >= 2) or (now - last_emit[0] >= 0.25):
                    last_emit[0] = now
                    last_emit[1] = pct
                    self._update_state_ready.emit({
                        **base_state,
                        "status": "downloading",
                        "progress": min(99, max(0, pct)),
                        "downloadedBytes": downloaded,
                        "totalBytes": total,
                    })

            try:
                setup_path = download_update_file(dl_url, asset_name, on_progress=_on_progress)
                launch_installer_and_prepare_exit(setup_path)
                self._update_state_ready.emit({
                    **base_state,
                    "status": "installing",
                    "progress": 100,
                })
            except Exception as exc:
                self._update_state_ready.emit({
                    **base_state,
                    "status": "error",
                    "error": str(exc) or "Güncelleme indirilemedi.",
                })

        threading.Thread(target=_worker, daemon=True, name="muta-update-download").start()

    def dismiss_update_banner(self) -> None:
        self._update_state = {**self._update_state, "dismissed": True}
        self.push_state()

    def open_release_page(self) -> None:
        url = str(self._update_state.get("releasePageUrl") or f"https://github.com/{DEFAULT_GITHUB_REPO}/releases")
        if is_safe_github_url(url):
            webbrowser.open(url)

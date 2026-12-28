from __future__ import annotations

import argparse
import ctypes
import json
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from muta.core.catalog import FeatureCatalog
from muta.core.library_store import LibraryStore
from muta.core.settings import SettingsStore, set_windows_autostart
from muta.core.single_instance import SingleInstanceGuard
from muta.core.toolchain import Toolchain
from muta.ui.main_window import MainWindow
from muta.ui.tray import TrayManager
from muta.win32.context_menu import set_windows_context_menu
from muta.win32.foreground_guard import ForegroundGuard
from muta.win32.global_drag import GlobalDragController
from muta.win32.hotkeys import GlobalHotkeyManager


def run_smoke_test(screenshot_dir: Path | None = None) -> int:
    app = QApplication.instance() or QApplication([])
    smoke_tmp = tempfile.TemporaryDirectory(prefix="muta_smoke_")
    smoke_root = Path(smoke_tmp.name)
    catalog = FeatureCatalog.load()
    settings = SettingsStore(smoke_root / "settings.json")
    library = LibraryStore(smoke_root / "library.json")
    toolchain = Toolchain()
    win = MainWindow(catalog, settings, library, toolchain, enable_sidecar=False)
    win._engine_ready = True
    win._engine_starting = False
    win.show()

    def wait_ms(ms: int) -> None:
        el = QEventLoop()
        QTimer.singleShot(ms, el.quit)
        el.exec()

    loop = QEventLoop()
    win.web.loadFinished.connect(lambda _ok: QTimer.singleShot(800, loop.quit))
    QTimer.singleShot(6000, loop.quit)
    loop.exec()

    out: dict = {
        "ok": True,
        "window_title": win.windowTitle(),
        "window_size": [win.width(), win.height()],
        "catalog_formats": len(catalog.conversion_matrix),
        "toolchain": {k: v.available for k, v in toolchain.status().items()},
        "engine_available": win.download_engine.is_available,
    }

    if screenshot_dir is not None:
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        downloads_png = screenshot_dir / "v2_downloads.png"
        bench_empty_png = screenshot_dir / "v2_bench_empty.png"
        bench_loaded_png = screenshot_dir / "v2_bench_loaded.png"
        library_png = screenshot_dir / "v2_library.png"
        settings_png = screenshot_dir / "v2_settings.png"
        wheel_png = screenshot_dir / "v2_wheel.png"

        # 1. Downloads workspace with realistic sample items
        win._active_tab = "downloads"
        win._engine_downloads = [
            {
                "id": "demo-1",
                "fileName": "ubuntu-24.04.2-desktop-amd64.iso",
                "url": "https://releases.ubuntu.com/24.04/ubuntu-24.04.2-desktop-amd64.iso",
                "kind": "http",
                "status": "downloading",
                "percent": 64.2,
                "downloaded": 3880000000,
                "size": 6040000000,
                "speed": 48200000,
                "etaSeconds": 45,
                "category": "disk-images",
                "path": str(Path.home() / "Downloads" / "ubuntu-24.04.2-desktop-amd64.iso"),
            },
            {
                "id": "demo-2",
                "fileName": "Qwen2.5-7B-Instruct-Q4_K_M.gguf",
                "url": "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main/qwen.gguf",
                "kind": "http",
                "status": "completed",
                "percent": 100.0,
                "downloaded": 4680000000,
                "size": 4680000000,
                "speed": 0,
                "etaSeconds": 0,
                "category": "other",
                "path": str(Path.home() / "Downloads" / "Qwen2.5-7B-Instruct-Q4_K_M.gguf"),
            },
            {
                "id": "demo-3",
                "fileName": "blender-4.4.0-windows-x64.zip",
                "url": "https://download.blender.org/release/Blender4.4/blender-4.4.0-windows-x64.zip",
                "kind": "http",
                "status": "paused",
                "percent": 28.5,
                "downloaded": 112000000,
                "size": 392000000,
                "speed": 0,
                "etaSeconds": None,
                "category": "archives",
                "path": str(Path.home() / "Downloads" / "blender-4.4.0-windows-x64.zip"),
            },
        ]
        win.push_state()
        wait_ms(400)
        win.grab().save(str(downloads_png))

        # 2. Empty Workbench
        win._active_tab = "bench"
        win.push_state()
        wait_ms(350)
        win.grab().save(str(bench_empty_png))

        # 3. Loaded Workbench
        tmp_pdf = Path(tempfile.gettempdir()) / "ornek_rapor.pdf"
        if not tmp_pdf.exists():
            tmp_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        win.add_files([tmp_pdf])
        wait_ms(350)
        win.grab().save(str(bench_loaded_png))

        # 4. Library
        win._active_tab = "library"
        win.push_state()
        wait_ms(350)
        win.grab().save(str(library_png))

        # 5. Inline Settings
        win._active_tab = "settings"
        win.push_state()
        wait_ms(350)
        win.grab().save(str(settings_png))

        # 6. Vector Wheel
        win.wheel.open_at(
            420,
            320,
            mode="tools",
            files=[tmp_pdf],
            scale=settings.value.wheel_scale,
            style=settings.value.wheel_style,
            sound_feedback=False,
        )
        wait_ms(220)
        win.wheel.grab().save(str(wheel_png))
        out["wheel_visible"] = win.wheel.isVisible()
        out["screenshots"] = [
            str(downloads_png),
            str(bench_empty_png),
            str(bench_loaded_png),
            str(library_png),
            str(settings_png),
            str(wheel_png),
        ]
    else:
        win.wheel.open_at(400, 300, mode="convert", sound_feedback=False)
        app.processEvents()
        out["wheel_visible"] = win.wheel.isVisible()

    win.close_all_aux()
    win._server.stop()
    win.deleteLater()
    smoke_tmp.cleanup()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="muta")
    parser.add_argument("--smoke-test", action="store_true", help="UI duman testi çalıştır ve çık")
    parser.add_argument("--background", "--autostart", dest="background", action="store_true", help="Sistem tepsisinde arka planda başlat")
    parser.add_argument("--screenshot-dir", type=Path, default=None, help="Duman testi ekran görüntüsü klasörü")
    parser.add_argument("--open", dest="open_path", type=str, default=None, help="Dosyayı tezgâhta aç")
    parser.add_argument("--quick-convert", nargs=2, metavar=("FMT", "PATH"), default=None, help="Dosyayı hızlı dönüştür")
    parser.add_argument("--quick-tool", nargs=2, metavar=("TOOL", "PATH"), default=None, help="Dosya üzerinde hızlı araç çalıştır")
    parser.add_argument("files", nargs="*", help="Tezgâha eklenecek dosya yolları")
    args = parser.parse_args(argv)

    if args.smoke_test:
        return run_smoke_test(args.screenshot_dir)

    cli_payload: dict | None = None
    if args.quick_convert:
        cli_payload = {"action": "quick-convert", "format": args.quick_convert[0], "path": args.quick_convert[1]}
    elif args.quick_tool:
        cli_payload = {"action": "quick-tool", "tool": args.quick_tool[0], "path": args.quick_tool[1]}
    elif args.open_path:
        cli_payload = {"action": "open", "paths": [args.open_path]}
    elif args.files:
        cli_payload = {"action": "open", "paths": list(args.files)}

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Muta.Desktop.App")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("Muta")
    app.setApplicationDisplayName("Muta")

    instance_guard = SingleInstanceGuard("Muta_SingleInstance_v1", app)
    if instance_guard.try_notify_existing(cli_payload):
        return 0
    instance_guard.start_listening()

    catalog = FeatureCatalog.load()
    settings = SettingsStore()
    if getattr(sys, "frozen", False):
        set_windows_autostart(bool(settings.value.launch_at_login))
    set_windows_context_menu(bool(settings.value.context_menu_enabled))
    start_in_background = bool(args.background and not cli_payload)
    app.setQuitOnLastWindowClosed(not (settings.value.keep_in_tray or start_in_background))

    library = LibraryStore()
    toolchain = Toolchain()

    win = MainWindow(catalog, settings, library, toolchain, enable_sidecar=True)

    def _handle_cli_command(cmd: object) -> None:
        if not isinstance(cmd, dict):
            win.bring_to_front()
            return
        act = cmd.get("action")
        if act == "quick-convert" and cmd.get("path") and cmd.get("format"):
            p = Path(str(cmd["path"]))
            if p.exists():
                win.bring_to_front()
                win.add_files([p])
                win.run_conversion([p], str(cmd["format"]))
        elif act == "quick-tool" and cmd.get("path") and cmd.get("tool"):
            p = Path(str(cmd["path"]))
            if p.exists():
                win.bring_to_front()
                win.add_files([p])
                win.run_tool_interactive(str(cmd["tool"]), [p])
        elif act == "open" and cmd.get("paths"):
            paths = [Path(str(x)) for x in cmd["paths"] if Path(str(x)).exists()]
            win.bring_to_front()
            if paths:
                win.add_files(paths)
        else:
            win.bring_to_front()

    instance_guard.activation_requested.connect(win.bring_to_front)
    instance_guard.command_received.connect(_handle_cli_command)

    drag_ctrl = GlobalDragController(settings, win)
    drag_ctrl.wheel_requested.connect(
        lambda mode, x, y: win.wheel.open_pending_ole(
            x,
            y,
            mode=mode,
            scale=settings.value.wheel_scale,
            style=settings.value.wheel_style,
            sound_feedback=settings.value.sound_feedback,
        )
    )
    drag_ctrl.wheel_mode_changed.connect(win.wheel.switch_mode)
    drag_ctrl.wheel_dismissed.connect(win.wheel.dismiss_from_drag)
    drag_ctrl.start()

    hotkeys = GlobalHotkeyManager(win)
    fg_guard = ForegroundGuard()
    app.installNativeEventFilter(hotkeys.event_filter)

    def _on_web_hotkey() -> None:
        if fg_guard.should_pause(settings.value.excluded_apps, settings.value.pause_on_fullscreen):
            return
        win.open_web_download_from_clipboard()

    hotkeys.web_download_triggered.connect(_on_web_hotkey)

    def _toggle_wheel(checked: bool) -> None:
        settings.value.global_wheel_enabled = checked
        settings.save()
        win.set_status("Masaüstü çarkı açıldı." if checked else "Masaüstü çarkı kapatıldı.")
        win.push_state()

    def _on_wheel_toggle_hotkey() -> None:
        new_val = not bool(settings.value.global_wheel_enabled)
        if tray is not None:
            tray.act_wheel.setChecked(new_val)
        _toggle_wheel(new_val)

    hotkeys.wheel_toggle_triggered.connect(_on_wheel_toggle_hotkey)
    win.hotkey_changed.connect(hotkeys.register_toggle_hotkey)

    tray: TrayManager | None = None

    def _cleanup() -> None:
        drag_ctrl.stop()
        hotkeys.unregister()
        if tray is not None:
            tray.hide()
        win.close_all_aux()
        win._server.stop()
        instance_guard.close()

    def _quit_app() -> None:
        _cleanup()
        app.quit()

    app.aboutToQuit.connect(_cleanup)
    win.quit_requested.connect(_quit_app)

    tray = TrayManager(
        parent=win,
        on_show=win.bring_to_front,
        on_shelf=lambda: (win.shelf.show(), win.shelf.raise_()),
        on_settings=win.open_settings_window,
        on_toggle_wheel=_toggle_wheel,
        on_quit=_quit_app,
    )
    tray.act_wheel.setChecked(settings.value.global_wheel_enabled)
    win.wheel_enabled_changed.connect(tray.act_wheel.setChecked)
    tray.show()

    if start_in_background:
        # Pencereyi göstermeden native HWND oluştur; global kısayollar arka planda çalışır.
        _ = int(win.winId())
    else:
        win.show()
    if cli_payload:
        QTimer.singleShot(350, lambda: _handle_cli_command(cli_payload))
    QTimer.singleShot(
        200,
        lambda: (
            hotkeys.register(int(win.winId())),
            hotkeys.register_toggle_hotkey(settings.value.wheel_toggle_hotkey),
        ),
    )

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

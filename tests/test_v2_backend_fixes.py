from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtWidgets import QApplication

from muta.core.catalog import FeatureCatalog
from muta.core.library_store import LibraryStore
from muta.core.settings import SettingsStore, set_windows_autostart
from muta.core.toolchain import Toolchain
from muta.engines.download_engine import DownloadEngine
from muta.engines.router import ConversionRouter
from muta.ui.main_window import MainWindow


def _ensure_qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_apply_settings_ignores_computed_resolved_theme_and_syncs_wheel_signal(tmp_path: Path) -> None:
    _ensure_qapp()
    win = MainWindow(
        FeatureCatalog.load(),
        SettingsStore(tmp_path / "settings.json"),
        LibraryStore(tmp_path / "library.json"),
        Toolchain(),
        enable_sidecar=False,
    )
    try:
        emitted: list[bool] = []
        win.wheel_enabled_changed.connect(emitted.append)

        # Simulate frontend sending full snapshot settings including computed resolved_theme
        raw = json.dumps({
            "theme": "light",
            "resolved_theme": "light",
            "global_wheel_enabled": False,
        })
        win.apply_settings_json(raw)

        # Method must remain callable and snapshot_json must succeed
        assert callable(win.settings.value.resolved_theme)
        assert win.settings.value.resolved_theme() == "light"
        snap = json.loads(win.snapshot_json())
        assert snap["settings"]["resolved_theme"] == "light"
        assert snap["settings"]["global_wheel_enabled"] is False
        assert emitted == [False]
    finally:
        win.close_all_aux()
        win._server.stop()
        win.deleteLater()


def test_download_web_empty_selection_refuses_multi_item_carousel(tmp_path: Path) -> None:
    _ensure_qapp()
    win = MainWindow(
        FeatureCatalog.load(),
        SettingsStore(tmp_path / "settings.json"),
        LibraryStore(tmp_path / "library.json"),
        Toolchain(),
        enable_sidecar=False,
    )
    try:
        win._web_probe["items"] = [{"id": 1, "kind": "photo"}, {"id": 2, "kind": "photo"}]
        called = False

        def _fake_start(*_args, **_kwargs):
            nonlocal called
            called = True

        win.start_web_download = _fake_start  # type: ignore[method-assign]
        win.bridge.downloadWeb("https://www.instagram.com/p/DEMO/", "photos", 0, "[]")
        assert called is False
        assert "en az bir öğe" in win._status_text.lower()
    finally:
        win.close_all_aux()
        win._server.stop()
        win.deleteLater()


def test_safe_auto_extract_avoids_double_nested_folder(tmp_path: Path) -> None:
    _ensure_qapp()
    zip_path = tmp_path / "sample.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("hello.txt", "ok")

    win = MainWindow(
        FeatureCatalog.load(),
        SettingsStore(tmp_path / "settings.json"),
        LibraryStore(tmp_path / "library.json"),
        Toolchain(),
        enable_sidecar=False,
    )
    try:
        win._safe_auto_extract(zip_path)
        assert (tmp_path / "sample" / "hello.txt").is_file()
        assert not (tmp_path / "sample" / "sample" / "hello.txt").exists()
    finally:
        win.close_all_aux()
        win._server.stop()
        win.deleteLater()


def test_library_store_preserves_url_without_backslash_mangling(tmp_path: Path) -> None:
    store = LibraryStore(tmp_path / "library.json")
    out_file = tmp_path / "model.gguf"
    out_file.write_bytes(b"data")
    url = "https://example.com/dir/model.gguf"
    entry = store.add("Muta İndirme", [url], [out_file])
    assert entry.inputs == [url]
    reloaded = LibraryStore(tmp_path / "library.json")
    assert reloaded.entries[0].inputs == [url]


def test_read_qr_code_empty_image_writes_no_txt_file(tmp_path: Path) -> None:
    img_path = tmp_path / "blank.png"
    out_dir = tmp_path / "out"
    Image.new("RGB", (120, 120), (255, 255, 255)).save(img_path)

    router = ConversionRouter(Toolchain())
    res = router.run_tool("readQRCode", [img_path], output_dir=out_dir)
    assert res.qr_codes == []
    assert res.outputs == []
    assert not out_dir.exists() or list(out_dir.glob("*_qr.txt")) == []


def test_browser_integration_status_requires_registered_host(tmp_path: Path) -> None:
    fake_dir = tmp_path / "engine"
    fake_dir.mkdir(parents=True)
    fake_host = fake_dir / "muta-native-host.exe"
    fake_host.write_bytes(b"stub")

    sidecar = DownloadEngine(engine_dir=fake_dir, data_dir=tmp_path / "data")
    fake_stdout = json.dumps([
        {
            "browser": "chrome",
            "installed": True,
            "registered": False,
            "pointsToThisHost": False,
        }
    ])
    fake_proc = subprocess.CompletedProcess(args=[str(fake_host), "status"], returncode=0, stdout=fake_stdout, stderr="")
    with patch("muta.engines.download_engine.subprocess.run", return_value=fake_proc):
        st = sidecar.browser_integration_status()
    assert st["nativeHostPresent"] is True
    assert st["available"] is False


def test_set_windows_autostart_frozen_mode_omits_module_flag() -> None:
    captured: list[str] = []

    class _FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    def _fake_set(_key, _name, _reserved, _typ, value):
        captured.append(value)

    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "executable", r"C:\Apps\Muta\Muta.exe"),
        patch("winreg.OpenKey", return_value=_FakeKey()),
        patch("winreg.SetValueEx", side_effect=_fake_set),
    ):
        assert set_windows_autostart(True) is True

    assert captured == [r'"C:\Apps\Muta\Muta.exe" --background']


def test_packaging_includes_engine_and_excludes_data() -> None:
    root = Path(__file__).resolve().parents[1]
    build_py = (root / "build_exe.py").read_text(encoding="utf-8")
    spec = (root / "Muta.spec").read_text(encoding="utf-8")

    for content in (build_py, spec):
        assert "muta-engine.exe" in content
        assert "muta-native-host.exe" in content
        assert "portable.txt" in content
        assert "THIRD-PARTY-LICENSES.txt" in content
        assert "extension" in content
        assert "engine/data" not in content and "engine\\data" not in content

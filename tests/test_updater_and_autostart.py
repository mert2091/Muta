from __future__ import annotations

import io
import json
import sys
import types
import urllib.error
from pathlib import Path
from unittest.mock import patch

import pytest

from muta.core.settings import AppSettings, SettingsStore, set_windows_autostart
from muta.core.updater import (
    MAX_UPDATE_BYTES,
    build_updater_batch_script,
    check_for_updates,
    download_update_file,
    is_newer_version,
    is_safe_github_url,
    parse_version_tuple,
    sanitized_subprocess_env,
    select_installer_asset,
)


def test_parse_version_and_comparison() -> None:
    assert parse_version_tuple("v3.3.1") == (3, 3, 1)
    assert parse_version_tuple("3.4") == (3, 4)
    assert is_newer_version("v3.4.0", "3.3.1") is True
    assert is_newer_version("3.3.2", "3.3.1") is True
    assert is_newer_version("v3.3.1", "3.3.1") is False
    assert is_newer_version("v3.3.0", "3.3.1") is False
    assert is_newer_version("v3.4", "3.3.9") is True


def test_is_safe_github_url() -> None:
    assert is_safe_github_url("https://api.github.com/repos/mert2091/Muta/releases/latest")
    assert is_safe_github_url("https://github.com/mert2091/Muta/releases/download/v3.4.0/MutaSetup-3.4.0.exe")
    assert is_safe_github_url("https://objects.githubusercontent.com/some/file.exe")
    assert not is_safe_github_url("http://github.com/mert2091/Muta/releases")
    assert not is_safe_github_url("https://evil.example.com/MutaSetup.exe")
    assert not is_safe_github_url("file:///C:/Windows/System32/cmd.exe")
    assert not is_safe_github_url("")


def test_select_installer_asset_prefers_setup_exe() -> None:
    assets = [
        {
            "name": "Muta-portable.zip",
            "browser_download_url": "https://github.com/mert2091/Muta/releases/download/v3.4.0/Muta-portable.zip",
            "size": 100,
        },
        {
            "name": "Muta.exe",
            "browser_download_url": "https://github.com/mert2091/Muta/releases/download/v3.4.0/Muta.exe",
            "size": 200,
        },
        {
            "name": "MutaSetup-3.4.0.exe",
            "browser_download_url": "https://github.com/mert2091/Muta/releases/download/v3.4.0/MutaSetup-3.4.0.exe",
            "size": 310000000,
        },
    ]
    url, name, size = select_installer_asset(assets)
    assert name == "MutaSetup-3.4.0.exe"
    assert size == 310000000
    assert url.endswith("MutaSetup-3.4.0.exe")


def test_select_installer_asset_falls_back_to_safe_exe() -> None:
    assets = [
        {
            "name": "MutaSetup-evil.exe",
            "browser_download_url": "https://evil.example/MutaSetup-evil.exe",
            "size": 10,
        },
        {
            "name": "Muta-3.4.0.exe",
            "browser_download_url": "https://github.com/mert2091/Muta/releases/download/v3.4.0/Muta-3.4.0.exe",
            "size": 50,
        },
    ]
    url, name, size = select_installer_asset(assets)
    assert name == "Muta-3.4.0.exe"
    assert size == 50
    assert "github.com" in url


class _FakeResp:
    def __init__(self, body: bytes, headers: dict[str, str] | None = None) -> None:
        self._buf = io.BytesIO(body)
        self.headers = headers or {}

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeOpener:
    def __init__(self, resp=None, exc=None) -> None:
        self._resp = resp
        self._exc = exc

    def open(self, req, timeout=10):
        if self._exc is not None:
            raise self._exc
        return self._resp


def test_check_for_updates_available_and_up_to_date() -> None:
    payload = {
        "tag_name": "v3.4.0",
        "body": "Otomatik güncelleyici eklendi.",
        "html_url": "https://github.com/mert2091/Muta/releases/tag/v3.4.0",
        "assets": [
            {
                "name": "MutaSetup-3.4.0.exe",
                "browser_download_url": "https://github.com/mert2091/Muta/releases/download/v3.4.0/MutaSetup-3.4.0.exe",
                "size": 320000000,
            }
        ],
    }
    raw = json.dumps(payload).encode("utf-8")

    with patch("muta.core.updater._build_safe_opener", return_value=_FakeOpener(_FakeResp(raw))):
        res = check_for_updates("mert2091/Muta", current_version="3.3.1")
        assert res.ok is True
        assert res.update_available is True
        assert res.latest_version == "v3.4.0"
        assert res.asset_name == "MutaSetup-3.4.0.exe"

    with patch("muta.core.updater._build_safe_opener", return_value=_FakeOpener(_FakeResp(raw))):
        res2 = check_for_updates("mert2091/Muta", current_version="3.4.0")
        assert res2.ok is True
        assert res2.update_available is False


def test_check_for_updates_http_and_network_errors() -> None:
    err_404 = urllib.error.HTTPError("https://api.github.com/...", 404, "Not Found", None, None)
    with patch("muta.core.updater._build_safe_opener", return_value=_FakeOpener(exc=err_404)):
        res = check_for_updates("mert2091/Muta")
        assert res.ok is False
        assert "bulunamadı" in res.error_message

    err_403 = urllib.error.HTTPError("https://api.github.com/...", 403, "Forbidden", None, None)
    with patch("muta.core.updater._build_safe_opener", return_value=_FakeOpener(exc=err_403)):
        res = check_for_updates("mert2091/Muta")
        assert res.ok is False
        assert "sınırına" in res.error_message

    err_net = urllib.error.URLError("offline")
    with patch("muta.core.updater._build_safe_opener", return_value=_FakeOpener(exc=err_net)):
        res = check_for_updates("mert2091/Muta")
        assert res.ok is False
        assert "İnternet" in res.error_message


def test_download_update_file_valid_and_invalid() -> None:
    url = "https://github.com/mert2091/Muta/releases/download/v3.4.0/MutaSetup-3.4.0.exe"
    progress_calls: list[tuple[int, int]] = []
    valid_bytes = b"MZ" + b"\x00" * 100
    with patch(
        "muta.core.updater._build_safe_opener",
        return_value=_FakeOpener(_FakeResp(valid_bytes, {"Content-Length": str(len(valid_bytes))})),
    ):
        path = download_update_file(url, "MutaSetup-3.4.0.exe", on_progress=lambda d, t: progress_calls.append((d, t)))
        try:
            assert path.exists()
            assert path.read_bytes().startswith(b"MZ")
            assert progress_calls
        finally:
            if path.exists():
                path.unlink()
            if path.parent.exists():
                path.parent.rmdir()

    with pytest.raises(ValueError, match="Güvenli olmayan"):
        download_update_file("https://evil.example/MutaSetup.exe")

    with patch(
        "muta.core.updater._build_safe_opener",
        return_value=_FakeOpener(_FakeResp(b"NOT_AN_EXE", {"Content-Length": "10"})),
    ):
        with pytest.raises(ValueError, match="kurulum dosyası"):
            download_update_file(url, "MutaSetup-3.4.0.exe")

    with patch(
        "muta.core.updater._build_safe_opener",
        return_value=_FakeOpener(_FakeResp(b"MZ", {"Content-Length": str(MAX_UPDATE_BYTES + 1)})),
    ):
        with pytest.raises(ValueError, match="maksimum boyutu"):
            download_update_file(url, "MutaSetup-3.4.0.exe")


def test_sanitized_env_and_batch_script() -> None:
    env = sanitized_subprocess_env(
        {
            "PATH": "C:\\Windows",
            "_MEIPASS2": "C:\\temp\\old",
            "PYTHONHOME": "C:\\py",
            "PYTHONPATH": "C:\\src",
            "TCL_LIBRARY": "C:\\tcl",
            "TK_LIBRARY": "C:\\tk",
            "KEEP": "1",
        }
    )
    assert env == {"PATH": "C:\\Windows", "KEEP": "1"}

    bat = build_updater_batch_script(12345, relaunch_frozen=True)
    assert "PID eq 12345" in bat
    assert 'start /wait "" "%MUTA_SETUP%" /SILENT /NORESTART /SP- /CLOSEAPPLICATIONS' in bat
    assert 'if exist "%MUTA_TARGET_EXE%" start "" "%MUTA_TARGET_EXE%"' in bat
    assert "\r\n" in bat


def test_app_settings_auto_check_updates_persistence(tmp_path: Path) -> None:
    cfg = tmp_path / "settings.json"
    store = SettingsStore(cfg)
    assert store.value.auto_check_updates is True
    store.value.auto_check_updates = False
    store.save()

    reloaded = SettingsStore(cfg)
    assert reloaded.value.auto_check_updates is False
    assert AppSettings().auto_check_updates is True


def test_set_windows_autostart_writes_background_and_re_enables_approved() -> None:
    store: dict[tuple[str, str], object] = {
        (r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run", "Muta"): b"\x03" + b"\x00" * 11
    }

    class _FakeKey:
        def __init__(self, path: str) -> None:
            self.path = path

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    fake_winreg = types.SimpleNamespace(
        HKEY_CURRENT_USER=1,
        KEY_SET_VALUE=2,
        KEY_QUERY_VALUE=4,
        REG_SZ=1,
        REG_BINARY=3,
        OpenKey=lambda root, path, *args: _FakeKey(path),
        SetValueEx=lambda key, name, reserved, typ, val: store.__setitem__((key.path, name), val),
        QueryValueEx=lambda key, name: (store[(key.path, name)], 0)
        if (key.path, name) in store
        else (_ for _ in ()).throw(FileNotFoundError()),
        DeleteValue=lambda key, name: store.pop((key.path, name), None),
    )

    with (
        patch.object(sys, "platform", "win32"),
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "executable", r"C:\Apps\Muta\Muta.exe"),
        patch.dict(sys.modules, {"winreg": fake_winreg}),
    ):
        assert set_windows_autostart(True) is True
        run_val = store[(r"Software\Microsoft\Windows\CurrentVersion\Run", "Muta")]
        assert run_val == r'"C:\Apps\Muta\Muta.exe" --background'
        approved_val = store[(r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run", "Muta")]
        assert isinstance(approved_val, (bytes, bytearray)) and approved_val[0] == 0x02

        assert set_windows_autostart(False) is True
        assert (r"Software\Microsoft\Windows\CurrentVersion\Run", "Muta") not in store

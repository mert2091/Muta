from muta.core.i18n import t
from muta.core.settings import AppSettings, SettingsStore
from muta.engines.web_download_engine import QUALITY_PRESETS, WebDownloadEngine
from muta.win32.foreground_guard import ForegroundGuard
from muta.win32.global_drag import active_chord_name, resolve_wheel_mode


def test_resolve_wheel_mode_default_and_custom_chords():
    assert active_chord_name(ctrl=True, shift=True, alt=False) == "Ctrl+Shift"
    assert resolve_wheel_mode(ctrl=False, shift=True, alt=False) == "convert"
    assert resolve_wheel_mode(ctrl=True, shift=False, alt=False) == "tools"
    assert resolve_wheel_mode(ctrl=False, shift=False, alt=True) == "actions"

    custom = AppSettings(chord_convert="Ctrl+Shift", chord_tools="Alt", chord_actions="Ctrl+Alt")
    assert resolve_wheel_mode(ctrl=True, shift=True, alt=False, settings=custom) == "convert"
    assert resolve_wheel_mode(ctrl=False, shift=False, alt=True, settings=custom) == "tools"
    assert resolve_wheel_mode(ctrl=True, shift=False, alt=True, settings=custom) == "actions"
    assert resolve_wheel_mode(ctrl=True, shift=False, alt=False, settings=custom) is None


def test_excluded_process_matching_case_and_exe_insensitive():
    excluded = ["Valorant", "Photoshop.exe", "FortniteClient-Win64-Shipping"]
    assert ForegroundGuard.matches_excluded("VALORANT", excluded)
    assert ForegroundGuard.matches_excluded("photoshop", excluded)
    assert ForegroundGuard.matches_excluded("FortniteClient-Win64-Shipping.exe", excluded)
    assert not ForegroundGuard.matches_excluded("explorer", excluded)


def test_web_quality_presets_up_to_8k():
    heights = {h for _, h in QUALITY_PRESETS}
    assert 4320 in heights  # 8K
    assert 2160 in heights  # 4K
    assert 1080 in heights
    assert "height<=4320" in WebDownloadEngine.build_format_selector(4320)
    assert WebDownloadEngine.build_format_selector(None) == "bv*+ba/b"


def test_settings_store_roundtrip_and_i18n(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    store.value.language = "en"
    store.value.wheel_style = "flat"
    store.value.chord_convert = "Ctrl+Shift"
    store.save()

    reloaded = SettingsStore(tmp_path / "settings.json")
    assert reloaded.value.language == "en"
    assert reloaded.value.wheel_style == "flat"
    assert reloaded.value.chord_convert == "Ctrl+Shift"
    assert t("nav_home", "tr") == "Ana Sayfa"
    assert t("nav_home", "en") == "Home"

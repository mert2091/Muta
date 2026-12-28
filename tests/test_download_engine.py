from __future__ import annotations

from pathlib import Path

from muta.engines.game_guard import detect_running_game, list_running_process_names
from muta.engines.hf_client import parse_hf_input
from muta.engines.download_engine import DownloadEngine, verify_sha256


def test_game_guard_snapshot() -> None:
    procs = list_running_process_names()
    assert isinstance(procs, set)
    # Smoke call must never raise
    res = detect_running_game([])
    assert res is None or isinstance(res, str)


def test_hf_parser_handles_repos_datasets_and_files() -> None:
    r1 = parse_hf_input("https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF")
    assert r1 == {
        "type": "repo",
        "kind": "model",
        "owner": "Qwen",
        "repo": "Qwen2.5-7B-Instruct-GGUF",
        "id": "Qwen/Qwen2.5-7B-Instruct-GGUF",
        "revision": "main",
    }

    r2 = parse_hf_input("hf:datasets/tatsu-lab/alpaca")
    assert r2 is not None and r2["kind"] == "dataset" and r2["id"] == "tatsu-lab/alpaca"

    r3 = parse_hf_input("https://huggingface.co/org/model/blob/main/weights.gguf")
    assert r3 is not None and r3["type"] == "file" and "/resolve/main/weights.gguf" in r3["url"]

    assert parse_hf_input("https://huggingface.co/models") is None
    assert parse_hf_input("https://example.com/file.zip") is None


def test_verify_sha256_matches_and_mismatches(tmp_path: Path) -> None:
    f = tmp_path / "sample.bin"
    f.write_bytes(b"muta-v2")
    res = verify_sha256(f)
    assert len(res["sha256"]) == 64
    assert res["matched"] is None

    ok = verify_sha256(f, res["sha256"])
    assert ok["matched"] is True

    bad = verify_sha256(f, "0" * 64)
    assert bad["matched"] is False


def test_download_engine_headless_bootstrap_and_control(tmp_path: Path) -> None:
    sidecar = DownloadEngine()
    assert sidecar.is_available, f"Missing engine binary at {sidecar.engine_exe}"

    started = sidecar.start(
        default_download_dir=str(tmp_path),
        default_connections=32,
        auto_categorize=True,
        timeout=15.0,
    )
    try:
        assert started, f"DownloadEngine failed to start: {sidecar.last_error}"
        info = sidecar.info()
        assert info.get("ok") is True
        assert info.get("enabled") is True

        items = sidecar.list_downloads(status="all", limit=10)
        assert isinstance(items, list)

        lim = sidecar.set_speed_limit(2 * 1024 * 1024)
        assert lim.get("ok") is True
        assert lim.get("enabled") is True
        assert lim.get("bytesPerSecond") == 2 * 1024 * 1024

        # Reset speed limit back to unlimited
        lim_off = sidecar.set_speed_limit(0)
        assert lim_off.get("ok") is True
        assert lim_off.get("enabled") is False

        bridge_st = sidecar.browser_integration_status()
        assert bridge_st["available"] is True
        assert Path(bridge_st["chromiumExtDir"]).is_dir()
        assert Path(bridge_st["firefoxExtDir"]).is_dir()
    finally:
        sidecar.stop()

from __future__ import annotations

import http.server
import json
import socketserver
import threading
from pathlib import Path

import pytest

from muta.core.toolchain import Toolchain
from muta.engines.web_download_engine import (
    WebDownloadEngine,
    WebDownloadError,
    _append_web_log,
    _extract_quality_options,
    classify_download_error,
    detect_social_platform,
    download_direct_image,
    extract_instagram_photos_from_json,
    extract_instagram_video_items,
    friendly_download_error,
    parse_selection_spec,
    suggest_download_mode,
    validate_public_url,
)


def test_platform_detection_and_mode_suggestion() -> None:
    assert detect_social_platform("https://www.instagram.com/p/C9abc123/") == ("instagram", "Instagram")
    assert detect_social_platform("https://instagram.com/user/reel/XYZ/") == ("instagram", "Instagram")
    assert detect_social_platform("https://www.tiktok.com/@demo/video/123456") == ("tiktok", "TikTok")
    assert detect_social_platform("https://www.tiktok.com/@demo/photo/123456") == ("tiktok", "TikTok")
    assert detect_social_platform("https://x.com/user/status/999") == ("twitter", "X / Twitter")
    assert detect_social_platform("https://www.pinterest.com/pin/12345/") == ("pinterest", "Pinterest")
    assert detect_social_platform("https://www.reddit.com/r/pics/comments/abc/demo/") == ("reddit", "Reddit")
    assert detect_social_platform("https://youtu.be/dQw4w9WgXcQ") == ("youtube", "YouTube")
    assert detect_social_platform("https://cdn.example.com/photo/banner.webp?w=1200") == ("image", "Doğrudan Görsel")

    assert suggest_download_mode("https://www.instagram.com/p/C9abc123/") == "photos"
    assert suggest_download_mode("https://www.instagram.com/reel/C9abc123/") == "video"
    assert suggest_download_mode("https://www.tiktok.com/@u/photo/77") == "photos"
    assert suggest_download_mode("https://www.tiktok.com/@u/video/77") == "video"
    assert suggest_download_mode("https://tr.pinterest.com/pin/77/") == "photos"


def test_validate_public_url_blocks_loopback_and_creds() -> None:
    assert validate_public_url("https://www.instagram.com/p/ABC/") == "https://www.instagram.com/p/ABC/"
    for bad in (
        "file:///C:/secret.txt",
        "http://localhost:8080/test",
        "http://127.0.0.1/admin",
        "http://192.168.1.5/cam.jpg",
        "http://user:pass@example.com/video.mp4",
        "https://printer.local/image.png",
    ):
        with pytest.raises(ValueError):
            validate_public_url(bad)


def test_extract_instagram_photos_and_video_items_from_carousel_json() -> None:
    carousel = {
        "title": "Karusel Gönderi",
        "entries": [
            {
                "id": "slide1",
                "thumbnails": [
                    {"url": "https://scontent.cdninstagram.com/v/s640x640/low.jpg", "width": 640, "height": 640},
                    {"url": "https://scontent.cdninstagram.com/v/c0.0.720.720/crop.jpg", "width": 720, "height": 720},
                    {"url": "https://scontent.cdninstagram.com/v/full.jpg", "width": 1080, "height": 1350},
                ],
            },
            {
                "id": "slide2",
                "duration": 14.5,
                "formats": [{"url": "https://scontent.cdninstagram.com/v/reel.mp4", "height": 1920}],
            },
            {
                "id": "slide3",
                "thumbnails": [
                    {"url": "https://evil.example.com/fake.jpg", "width": 4000, "height": 4000},
                    {"url": "https://instagram.fada1-1.fna.fbcdn.net/v/clean.jpg", "width": 1080, "height": 1080},
                ],
            },
        ],
    }
    raw = json.dumps(carousel)
    photos = extract_instagram_photos_from_json(raw)
    assert photos == [
        "https://scontent.cdninstagram.com/v/full.jpg",
        "https://instagram.fada1-1.fna.fbcdn.net/v/clean.jpg",
    ]
    assert extract_instagram_video_items(raw) == [2]


def test_friendly_download_error_messages() -> None:
    assert "Tarayıcı Çerezi" in friendly_download_error("ERROR: Instagram sent an empty media response, login required")
    assert "istek sınırına" in friendly_download_error("HTTP Error 429: Too Many Requests")
    assert "DRM korumalı" in friendly_download_error("This video is DRM protected")
    assert "<link>" in friendly_download_error("ERROR: Failed on https://secret.token.url/abc?sig=123")


def test_download_direct_image_against_local_stub(tmp_path: Path) -> None:
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04\x00\x01"
        b"\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(png_bytes)))
            self.end_headers()
            self.wfile.write(png_bytes)

        def log_message(self, fmt, *args) -> None:
            pass

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        out = download_direct_image(
            f"http://127.0.0.1:{port}/sample",
            tmp_path,
            name_prefix="SosyalTest",
            _allow_local_test=True,
        )
        assert out.exists()
        assert out.suffix == ".png"
        assert out.read_bytes() == png_bytes
    finally:
        srv.shutdown()
        srv.server_close()


def test_toolchain_detects_gallery_dl() -> None:
    tc = Toolchain()
    status = tc.status()
    assert "gallery-dl" in status
    assert status["gallery-dl"].available, "İzole .venv içindeki gallery-dl algılanamadı"
    assert WebDownloadEngine.build_format_selector(None) == "bv*+ba/b"


def test_parse_selection_spec_ranges_and_keywords() -> None:
    assert parse_selection_spec("1, 3, 5", 7) == [1, 3, 5]
    assert parse_selection_spec("1-3, 5, 99", 7) == [1, 2, 3, 5]
    assert parse_selection_spec("5-2", 6) == [2, 3, 4, 5]
    assert parse_selection_spec("hepsi", 4) == [1, 2, 3, 4]
    assert parse_selection_spec("hiçbiri", 4) == []


def test_classify_download_error_and_logging(tmp_path: Path, monkeypatch) -> None:
    cls_auth = classify_download_error("ERROR: Instagram requires login / cookies")
    assert cls_auth["code"] == "auth_required"
    assert cls_auth["needs_cookies"] is True

    cls_429 = classify_download_error("HTTP Error 429: Too Many Requests")
    assert cls_429["code"] == "rate_limit"
    assert cls_429["needs_cookies"] is False

    err = WebDownloadError("HTTP Error 429", attempted=[{"engine": "yt-dlp", "status": "fail", "detail": "rate_limit"}])
    assert err.code == "rate_limit"
    assert len(err.attempted) == 1

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    _append_web_log("probe_fail", "instagram", "none", "auth_required", "https://secret.example/abc login required")
    log_file = tmp_path / "Muta" / "web_download.log"
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "code=auth_required" in content
    assert "<link>" in content


def test_extract_quality_options_and_gallery_dl_thumb_parsing(monkeypatch) -> None:
    entries = [
        {
            "duration": 60,
            "formats": [
                {"height": 720, "vcodec": "avc1.4d401f", "tbr": 1600},
                {"height": 1080, "vcodec": "vp09.00.40", "filesize": 24 * 1024 * 1024},
                {"height": 0, "vcodec": "none", "tbr": 128},
            ],
        }
    ]
    opts = _extract_quality_options(entries, 60)
    assert [o["height"] for o in opts] == [1080, 720]
    assert opts[0]["sizeMb"] == 24.0
    assert opts[0]["codec"] == "VP9"
    assert opts[1]["codec"] == "H.264"

    tc = Toolchain()
    eng = WebDownloadEngine(tc)
    fake_gdl = [
        [2, {"title": "Karusel Test", "username": "kapadokya"}],
        [3, "https://cdn.example.com/1.jpg", {"width": 1080, "height": 1350, "extension": "jpg"}],
        [3, "https://cdn.example.com/2.mp4", {"width": 1080, "height": 1920, "extension": "mp4", "duration": 14, "thumbnail": "https://cdn.example.com/2_th.jpg"}],
    ]
    monkeypatch.setattr(eng, "_run_subprocess", lambda cmd, timeout=25: (0, json.dumps(fake_gdl), ""))
    items, gdl_err = eng._inspect_with_gallery_dl("https://www.instagram.com/p/Demo123/")
    assert gdl_err == ""
    assert len(items) == 2
    assert items[0]["thumbUrl"] == "https://cdn.example.com/1.jpg"
    assert items[0]["uploader"] == "kapadokya"
    assert items[1]["kind"] == "video"
    assert items[1]["durationSec"] == 14
    assert items[1]["thumbUrl"] == "https://cdn.example.com/2_th.jpg"


def test_dpapi_cookie_locked_auto_fallback_to_none(monkeypatch) -> None:
    cls = classify_download_error("ERROR: Failed to decrypt with DPAPI")
    assert cls["code"] == "cookie_locked"
    assert cls["needs_cookies"] is False

    tc = Toolchain()
    eng = WebDownloadEngine(tc)
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], timeout: int | None = None):
        calls.append(cmd)
        if "--cookies-from-browser" in cmd:
            return (1, "", "ERROR: Failed to decrypt with DPAPI")
        payload = {
            "title": "Public Video",
            "uploader": "Demo",
            "duration": 20,
            "formats": [{"height": 720, "vcodec": "avc1", "tbr": 1000}],
        }
        return (0, json.dumps(payload), "")

    monkeypatch.setattr(eng, "_run_subprocess", fake_run)
    probe = eng.probe_url("https://youtu.be/3K3aq4Zvr8I", cookies_browser="chrome")
    assert len(calls) == 2
    assert "--cookies-from-browser" in calls[0]
    assert "--cookies-from-browser" not in calls[1]
    assert probe.title == "Public Video"
    assert probe.available_heights == [720]

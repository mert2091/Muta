from __future__ import annotations

import base64
import concurrent.futures
import io
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image

from muta.core.job_object import WindowsJobObject
from muta.core.toolchain import Toolchain

QUALITY_PRESETS: list[tuple[str, int | None]] = [
    ("Mevcut en iyi kalite", None),
    ("8K (4320p)", 4320),
    ("4K (2160p)", 2160),
    ("2K (1440p)", 1440),
    ("Full HD (1080p)", 1080),
    ("HD (720p)", 720),
    ("SD (480p)", 480),
    ("Düşük (360p)", 360),
]

IMAGE_EXTS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".avif",
    ".gif",
    ".heic",
    ".heif",
    ".bmp",
    ".tiff",
    ".tif",
)

MIME_EXT_MAP = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/pjpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/avif": ".avif",
    "image/gif": ".gif",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
    "image/svg+xml": ".svg",
}

TRUSTED_IG_CDN_SUFFIXES = ("instagram.com", "cdninstagram.com", "fbcdn.net")
MAX_IMAGE_BYTES = 200 * 1024 * 1024
VALID_COOKIES = ("none", "chrome", "edge", "brave", "firefox")


def _host_matches(host: str, domains: tuple[str, ...]) -> bool:
    h = host.lower().rstrip(".")
    return any(h == d or h.endswith("." + d) for d in domains)


def validate_public_url(url: str) -> str:
    """Genel http(s) URL doğrulaması: yerel ağ, loopback ve kimlik bilgili URL'leri reddeder."""
    raw = (url or "").strip()
    if not raw or len(raw) > 8192:
        raise ValueError("Geçerli bir herkese açık http(s) bağlantısı girin.")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("Yalnızca http:// veya https:// bağlantıları desteklenir.")
    if parsed.username or parsed.password:
        raise ValueError("Bağlantı içinde kullanıcı adı veya parola bulunamaz.")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise ValueError("Geçerli bir alan adı bulunamadı.")
    if host == "localhost" or host.endswith(".local"):
        raise ValueError("Yerel ağ veya localhost adresleri indirilemez.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved:
            raise ValueError("Özel ağ veya yerel IP adresleri indirilemez.")
    except ValueError as exc:
        if "adresleri" in str(exc):
            raise
    return raw


def detect_social_platform(url: str) -> tuple[str, str]:
    """URL'den sosyal medya platformu kimliğini ve Türkçe görünen adını döndürür."""
    parsed = urllib.parse.urlparse((url or "").strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    path = parsed.path.lower()

    if _host_matches(host, ("instagram.com", "instagr.am")):
        return ("instagram", "Instagram")
    if _host_matches(host, ("tiktok.com",)):
        return ("tiktok", "TikTok")
    if _host_matches(host, ("youtube.com", "youtu.be", "ytimg.com")):
        return ("youtube", "YouTube")
    if _host_matches(host, ("x.com", "twitter.com", "fxtwitter.com", "vxtwitter.com", "fixupx.com")):
        return ("twitter", "X / Twitter")
    if _host_matches(host, ("pinterest.com", "pinterest.co.uk", "pinterest.de", "pin.it")):
        return ("pinterest", "Pinterest")
    if _host_matches(host, ("reddit.com", "redd.it", "i.redd.it", "v.redd.it")):
        return ("reddit", "Reddit")
    if path.endswith(IMAGE_EXTS):
        return ("image", "Doğrudan Görsel")
    return ("web", "Web Medyası")


def suggest_download_mode(url: str) -> str:
    """Bağlantı yapısına göre varsayılan indirme türünü önerir ('photos' veya 'video')."""
    platform, _ = detect_social_platform(url)
    path = urllib.parse.urlparse((url or "").strip()).path.lower()
    if platform == "image":
        return "photos"
    if platform == "pinterest":
        return "photos"
    if platform == "tiktok" and "/photo/" in path:
        return "photos"
    if platform == "instagram" and re.match(r"^/(?:[a-z0-9._]{1,30}/)?p/", path):
        return "photos"
    return "video"


def parse_selection_spec(spec: str, max_id: int) -> list[int]:
    """'1, 3, 5', '1-3', '1-3, 5', 'hepsi' gibi seçimleri sıralı 1-tabanlı listeye çevirir."""
    if max_id <= 0:
        return []
    raw = (spec or "").strip().lower()
    if not raw or raw in ("hiçbiri", "hicbiri", "none", "0"):
        return []
    if raw in ("hepsi", "tümü", "tumu", "all", "*"):
        return list(range(1, max_id + 1))

    chosen: set[int] = set()
    for part in re.split(r"[,;\s]+", raw):
        token = part.strip()
        if not token:
            continue
        m_range = re.fullmatch(r"(\d+)\s*-\s*(\d+)", token)
        if m_range:
            a, b = int(m_range.group(1)), int(m_range.group(2))
            lo, hi = min(a, b), max(a, b)
            for idx in range(max(1, lo), min(max_id, hi) + 1):
                chosen.add(idx)
            continue
        if token.isdigit():
            val = int(token)
            if 1 <= val <= max_id:
                chosen.add(val)
    return sorted(chosen)


def _web_log_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return base / "Muta" / "web_download.log"


def _append_web_log(event: str, platform: str, cookies: str, code: str, detail: str) -> None:
    try:
        log_path = _web_log_path()
        log_path.parent.mkdir(parents=True, exist_ok=True)
        if log_path.exists() and log_path.stat().st_size > 200 * 1024:
            rotated = log_path.with_suffix(".log.old")
            if rotated.exists():
                rotated.unlink(missing_ok=True)
            log_path.replace(rotated)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        clean_detail = re.sub(r"https?://\S+", "<link>", (detail or "").replace("\n", " | "))[:350]
        line = f"[{ts}] {event} | platform={platform} | cookies={cookies} | code={code} | {clean_detail}\n"
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass


def _is_cookie_db_error(raw: str) -> bool:
    low = (raw or "").lower()
    return any(
        k in low
        for k in (
            "dpapi",
            "failed to decrypt",
            "could not copy",
            "cookie database",
            "app-bound",
        )
    )


def classify_download_error(raw: str) -> dict[str, Any]:
    """yt-dlp ve gallery-dl hatalarını kod, sade başlık, açıklama ve çerez önerisine ayırır."""
    text = raw or ""
    low = text.lower()
    lines = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip() and not ln.strip().startswith("[download]")
    ]
    chosen = [ln for ln in lines if "ERROR:" in ln] or lines[-3:]
    excerpt = re.sub(r"https?://\S+", "<link>", " | ".join(chosen)[:320])

    if _is_cookie_db_error(text):
        return {
            "code": "cookie_locked",
            "title": "Tarayıcı çerezleri kilitli",
            "message": (
                "Windows'ta Chrome/Edge çerezleri şifreli olduğu için okunamadı. "
                "Açık gönderiler için çerezsiz devam edebilir veya Firefox deneyebilirsin."
            ),
            "needs_cookies": False,
            "raw_excerpt": excerpt,
        }

    if any(k in low for k in ("sign in", "login", "cookies", "private", "age-restricted", "challenge", "authentication", "logged-in")):
        return {
            "code": "auth_required",
            "title": "Bu gönderi giriş istiyor",
            "message": (
                "Platform bu gönderiyi sadece hesabı açık olanlara gösteriyor. "
                "Tarayıcında giriş yaptıysan alttan Chrome veya Edge oturumuyla tekrar deneyebilirsin."
            ),
            "needs_cookies": True,
            "raw_excerpt": excerpt,
        }
    if any(k in low for k in ("429", "rate limit", "too many requests")):
        return {
            "code": "rate_limit",
            "title": "Çok sık istek gönderildi",
            "message": "Platform geçici istek sınırına ulaştı (429). 1-2 dakika bekleyip tekrar deneyin.",
            "needs_cookies": False,
            "raw_excerpt": excerpt,
        }
    if any(k in low for k in ("drm", "protected")):
        return {
            "code": "drm",
            "title": "Telif korumalı (DRM) medya",
            "message": "Bu medya DRM korumalı olduğu için indirilemez.",
            "needs_cookies": False,
            "raw_excerpt": excerpt,
        }
    if any(k in low for k in ("404", "not found", "deleted", "removed", "unavailable", "not available", "403", "forbidden")):
        return {
            "code": "not_found",
            "title": "Gönderi bulunamadı veya erişim kapalı",
            "message": "Bağlantı silinmiş, gizlenmiş ya da oturum gerektiriyor olabilir. Tarayıcı oturumuyla da deneyebilirsin.",
            "needs_cookies": True,
            "raw_excerpt": excerpt,
        }
    if any(k in low for k in ("unsupported url", "no video", "no media", "unable to extract")):
        return {
            "code": "no_media",
            "title": "İndirilebilir medya bulunamadı",
            "message": "Bu bağlantıda indirilebilir fotoğraf veya video algılanamadı. Doğrudan gönderi bağlantısını deneyin.",
            "needs_cookies": False,
            "raw_excerpt": excerpt,
        }
    return {
        "code": "unknown",
        "title": "Medya indirilemedi",
        "message": excerpt or "Bağlantıyı kontrol edip tekrar deneyin.",
        "needs_cookies": False,
        "raw_excerpt": excerpt,
    }


class WebDownloadError(RuntimeError):
    """Yapılandırılmış hata kodu, Türkçe açıklama ve denenen motor bilgisini taşıyan hata."""

    def __init__(
        self,
        raw_message: str,
        *,
        attempted: list[dict[str, str]] | None = None,
        classified: dict[str, Any] | None = None,
    ) -> None:
        info = classified or classify_download_error(raw_message)
        super().__init__(info["message"])
        self.code: str = str(info.get("code") or "unknown")
        self.title: str = str(info.get("title") or "Medya indirilemedi")
        self.message: str = str(info.get("message") or raw_message)
        self.needs_cookies: bool = bool(info.get("needs_cookies", False))
        self.raw_excerpt: str = str(info.get("raw_excerpt") or "")
        self.attempted: list[dict[str, str]] = attempted or []


def friendly_download_error(raw: str) -> str:
    """yt-dlp ve gallery-dl hata mesajlarını kullanıcı dostu Türkçe mesaja çevirir."""
    low = (raw or "").lower()
    if any(k in low for k in ("sign in", "login", "cookies", "private", "age-restricted", "challenge", "authentication")):
        return (
            "Bu gönderi oturum veya gizlilik gerektiriyor. Herkese açık bağlantı deneyin "
            "ya da alttan Tarayıcı Çerezi (Chrome/Edge) seçin."
        )
    if any(k in low for k in ("429", "rate limit", "too many requests")):
        return "Platform istek sınırına ulaştı. Biraz bekleyip tekrar deneyin."
    if any(k in low for k in ("drm", "protected")):
        return "Bu medya DRM korumalı olduğu için indirilemez."
    if any(k in low for k in ("unsupported url", "no video", "no media", "unable to extract")):
        return "İndirilebilir medya bulunamadı. Gönderinin doğrudan paylaşım bağlantısını deneyin."
    if any(k in low for k in ("403", "forbidden", "not available", "unavailable", "404")):
        return "Platform indirmeye izin vermedi. Bağlantı silinmiş veya oturum gerektiriyor olabilir."

    lines = [
        ln.strip()
        for ln in (raw or "").splitlines()
        if ln.strip() and not ln.strip().startswith("[download]")
    ]
    chosen = [ln for ln in lines if "ERROR:" in ln] or lines[-3:]
    summary = " | ".join(chosen)[:320]
    summary = re.sub(r"https?://\S+", "<link>", summary)
    return summary or "Medya indirilemedi. Bağlantıyı kontrol edip tekrar deneyin."


def _is_ytdlp_video_entry(entry: Any) -> bool:
    if not isinstance(entry, dict):
        return False
    dur = entry.get("duration")
    if isinstance(dur, (int, float)) and dur > 0:
        return True
    fmts = entry.get("formats")
    if isinstance(fmts, list) and any(isinstance(f, dict) and f.get("url") for f in fmts):
        return True
    return False


def _best_ig_thumbnail_url(entry: dict[str, Any]) -> tuple[str, int, int] | None:
    thumbs = entry.get("thumbnails")
    if not isinstance(thumbs, list):
        return None
    candidates: list[tuple[int, int, int, int, str, int, int]] = []
    for idx, th in enumerate(thumbs):
        if not isinstance(th, dict):
            continue
        url = th.get("url")
        if not isinstance(url, str):
            continue
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname:
            continue
        if not _host_matches(parsed.hostname, TRUSTED_IG_CDN_SUFFIXES):
            continue
        w = th.get("width")
        h = th.get("height")
        wi = int(w) if isinstance(w, int) and 0 < w <= 16384 else 0
        he = int(h) if isinstance(h, int) and 0 < h <= 16384 else 0
        decoded = urllib.parse.unquote(parsed.path + "?" + parsed.query)
        uncropped = 0 if re.search(r"(?:^|[_/=?])c[0-9]+\.", decoded) else 1
        unscaled = 0 if re.search(r"(?:^|[_/=?])[sp][0-9]+x[0-9]+", decoded) else 1
        candidates.append((uncropped, unscaled, wi * he, idx, url, wi, he))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    best = candidates[-1]
    return (best[4], best[5], best[6])


def extract_instagram_photos_from_json(raw_json: str) -> list[str]:
    """yt-dlp JSON çıktısından Instagram tekli veya karusel (çoklu) tam boyutlu fotoğraf URL'lerini ayıklar."""
    data = json.loads(raw_json)
    entries = data.get("entries") if isinstance(data.get("entries"), list) else [data]
    if not entries or len(entries) > 50:
        return []
    photos: list[str] = []
    for entry in entries:
        if _is_ytdlp_video_entry(entry):
            continue
        if isinstance(entry, dict):
            best = _best_ig_thumbnail_url(entry)
            if best:
                photos.append(best[0])
    return photos


def extract_instagram_video_items(raw_json: str) -> list[int] | None:
    """Karusel gönderide yalnızca video olan öğelerin 1-tabanlı sıra numaralarını döndürür."""
    data = json.loads(raw_json)
    entries = data.get("entries")
    if not isinstance(entries, list):
        return None
    items = [idx for idx, entry in enumerate(entries, start=1) if _is_ytdlp_video_entry(entry)]
    return items


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_local_test: bool = False) -> None:
        self._allow_local = allow_local_test

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        if not self._allow_local:
            validate_public_url(resolved)
        if req.full_url.startswith("https://") and resolved.startswith("http://"):
            raise ValueError("Medya sunucusu güvenli olmayan bir bağlantıya yönlendirdi.")
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def download_direct_image(
    url: str,
    out_dir: Path,
    name_prefix: str = "image",
    *,
    _allow_local_test: bool = False,
) -> Path:
    """Doğrudan görsel URL'sini MIME doğrulamalı ve güvenli akış sınırıyla indirir."""
    if not _allow_local_test:
        url = validate_public_url(url)
    out_dir.mkdir(parents=True, exist_ok=True)

    opener = urllib.request.build_opener(_SafeRedirectHandler(allow_local_test=_allow_local_test))
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
        },
    )
    with opener.open(req, timeout=25) as resp:
        ctype = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        ext = MIME_EXT_MAP.get(ctype)
        if not ext:
            path_ext = Path(urllib.parse.urlparse(resp.geturl()).path).suffix.lower()
            ext = path_ext if path_ext in IMAGE_EXTS else None
        if not ext:
            raise ValueError("Bağlantı geçerli bir görsel döndürmedi.")

        cl_raw = resp.headers.get("Content-Length")
        if cl_raw and cl_raw.isdigit() and int(cl_raw) > MAX_IMAGE_BYTES:
            raise ValueError("Görsel 200 MB sınırını aşıyor.")

        target = out_dir / f"{name_prefix}{ext}"
        idx = 2
        while target.exists():
            target = out_dir / f"{name_prefix}_{idx}{ext}"
            idx += 1

        total = 0
        with target.open("wb") as f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_IMAGE_BYTES:
                    target.unlink(missing_ok=True)
                    raise ValueError("Görsel 200 MB sınırını aşıyor.")
                f.write(chunk)

        if total == 0:
            target.unlink(missing_ok=True)
            raise ValueError("İndirilen görsel boş.")
    return target


@dataclass(frozen=True)
class WebMediaItem:
    id: int
    kind: str  # "photo" | "video"
    label: str
    width: int = 0
    height: int = 0
    thumb_url: str = ""
    thumb_data_url: str = ""
    duration_sec: int = 0


@dataclass(frozen=True)
class WebMediaProbe:
    title: str
    uploader: str
    duration_sec: int
    available_heights: list[int]
    thumbnail_url: str
    platform: str = "web"
    platform_label: str = "Web Medyası"
    has_video: bool = True
    photo_count: int = 0
    suggested_mode: str = "video"
    available_modes: list[str] = field(default_factory=lambda: ["video", "audio", "thumbnail"])
    items: list[dict[str, Any]] = field(default_factory=list)
    quality_options: list[dict[str, Any]] = field(default_factory=list)
    attempted: list[dict[str, str]] = field(default_factory=list)


def _fetch_thumb_data_url(url: str, *, _allow_local_test: bool = False) -> str:
    """Küçük önizleme görselini güvenli biçimde indirip 260px JPEG data URL'ye çevirir."""
    raw = (url or "").strip()
    if not raw:
        return ""
    if raw.startswith("data:image/"):
        return raw
    try:
        if not _allow_local_test:
            raw = validate_public_url(raw)
        opener = urllib.request.build_opener(_SafeRedirectHandler(allow_local_test=_allow_local_test))
        req = urllib.request.Request(
            raw,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                )
            },
        )
        max_bytes = 5 * 1024 * 1024
        with opener.open(req, timeout=5) as resp:
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = resp.read(32768)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    return ""
                chunks.append(chunk)
        if not chunks:
            return ""
        with Image.open(io.BytesIO(b"".join(chunks))) as im:
            im = im.convert("RGB")
            im.thumbnail((260, 260), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=72, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    except Exception:
        return ""


def _simplify_codec(vcodec: str) -> str:
    low = (vcodec or "").lower()
    if not low or low == "none":
        return ""
    if "av01" in low or "av1" in low:
        return "AV1"
    if "vp9" in low or "vp09" in low:
        return "VP9"
    if "hev1" in low or "hvc1" in low or "hevc" in low or "265" in low:
        return "H.265"
    if "avc" in low or "264" in low:
        return "H.264"
    return vcodec.split(".", 1)[0].upper()[:8]


def _extract_quality_options(entries: list[dict[str, Any]], duration_sec: int) -> list[dict[str, Any]]:
    by_height: dict[int, dict[str, Any]] = {}
    for entry in entries:
        dur = int(entry.get("duration") or duration_sec or 0)
        fmts = entry.get("formats")
        if not isinstance(fmts, list):
            continue
        for fmt in fmts:
            if not isinstance(fmt, dict):
                continue
            h = fmt.get("height")
            if not isinstance(h, int) or h <= 0:
                continue
            vcodec = str(fmt.get("vcodec") or "")
            if vcodec == "none":
                continue
            fsize = fmt.get("filesize") or fmt.get("filesize_approx") or 0
            tbr = fmt.get("tbr") or fmt.get("vbr") or 0
            size_mb: float | None = None
            if isinstance(fsize, (int, float)) and fsize > 0:
                size_mb = round(float(fsize) / (1024 * 1024), 1)
            elif isinstance(tbr, (int, float)) and tbr > 0 and dur > 0:
                size_mb = round((float(tbr) * dur) / 8192.0, 1)
            codec = _simplify_codec(vcodec)
            prev = by_height.get(h)
            if prev is None or (size_mb or 0) > (prev.get("sizeMb") or 0):
                label = f"8K ({h}p)" if h >= 4320 else f"4K ({h}p)" if h >= 2160 else f"2K ({h}p)" if h >= 1440 else f"{h}p"
                by_height[h] = {
                    "height": h,
                    "label": label,
                    "sizeMb": size_mb,
                    "codec": codec,
                }
    return [by_height[k] for k in sorted(by_height.keys(), reverse=True)]


class WebDownloadEngine:
    def __init__(self, toolchain: Toolchain) -> None:
        self._tc = toolchain

    @staticmethod
    def build_format_selector(max_height: int | None) -> str:
        if max_height is None:
            return "bv*+ba/b"
        return f"bv*[height<={max_height}]+ba/b[height<={max_height}]/bv*+ba/b"

    @staticmethod
    def _run_subprocess(cmd: list[str], timeout: int | None = None) -> tuple[int, str, str]:
        creation = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        with WindowsJobObject() as job:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creation,
            )
            job.assign_popen(proc)
            out, err = proc.communicate(timeout=timeout)
            return proc.returncode, out or "", err or ""

    @staticmethod
    def _cookie_args(cookies_browser: str) -> list[str]:
        b = (cookies_browser or "none").strip().lower()
        if b in ("chrome", "edge", "brave", "firefox"):
            return ["--cookies-from-browser", b]
        return []

    def _ytdlp_base(self, cookies_browser: str = "none") -> list[str]:
        ytdlp = self._tc.require("yt-dlp")
        cmd = [
            str(ytdlp),
            "--ignore-config",
            "--no-plugin-dirs",
            "--no-update",
            "--encoding",
            "utf-8",
            "--no-warnings",
            "--socket-timeout",
            "20",
            "--retries",
            "2",
        ]
        ffmpeg_info = self._tc.find("ffmpeg")
        if ffmpeg_info.available and ffmpeg_info.path is not None:
            cmd.extend(["--ffmpeg-location", str(ffmpeg_info.path.parent)])
        cmd.extend(self._cookie_args(cookies_browser))
        return cmd

    def _inspect_with_gallery_dl(self, url: str, cookies_browser: str = "none") -> tuple[list[dict[str, Any]], str]:
        gdl_info = self._tc.find("gallery-dl")
        if not gdl_info.available or gdl_info.path is None:
            return ([], "gallery-dl bulunamadı")
        cmd = [
            str(gdl_info.path),
            "--dump-json",
            "--range",
            "1-50",
            "--retries",
            "2",
            *self._cookie_args(cookies_browser),
            url,
        ]
        try:
            rc, out, err = self._run_subprocess(cmd, timeout=25)
            if rc != 0 or not out.strip():
                return ([], err or "gallery-dl boş yanıt döndürdü")
            parsed = json.loads(out)
        except Exception as exc:
            return ([], str(exc))

        post_title = ""
        post_uploader = ""
        items: list[dict[str, Any]] = []
        if isinstance(parsed, list):
            idx = 0
            for entry in parsed:
                if not isinstance(entry, list) or len(entry) < 2:
                    continue
                if entry[0] == 2 and isinstance(entry[1], dict):
                    pmeta = entry[1]
                    post_title = str(pmeta.get("title") or pmeta.get("description") or post_title)
                    author = pmeta.get("author")
                    post_uploader = str(
                        pmeta.get("username")
                        or (author.get("name", "") if isinstance(author, dict) else "")
                        or pmeta.get("uploader")
                        or post_uploader
                    )
                    continue
                if len(entry) >= 3 and entry[0] in (3, 5) and isinstance(entry[1], str):
                    idx += 1
                    asset_url = entry[1]
                    meta = entry[2] if isinstance(entry[2], dict) else {}
                    w = int(meta.get("width") or 0)
                    h = int(meta.get("height") or 0)
                    ext = str(meta.get("extension") or "").lower()
                    is_vid = ext in ("mp4", "mov", "webm", "mkv")
                    dur = int(meta.get("duration") or 0)
                    thumb_url = (
                        str(meta.get("thumbnail") or meta.get("display_url") or "")
                        if is_vid
                        else asset_url
                    )
                    author = meta.get("author")
                    uploader = str(
                        meta.get("username")
                        or (author.get("name", "") if isinstance(author, dict) else "")
                        or meta.get("uploader")
                        or post_uploader
                    )
                    items.append({
                        "id": idx,
                        "kind": "video" if is_vid else "photo",
                        "label": f"{idx}. Öğe · {'Video' if is_vid else 'Fotoğraf'}",
                        "width": w,
                        "height": h,
                        "thumbUrl": thumb_url,
                        "thumbDataUrl": "",
                        "durationSec": dur,
                        "title": str(meta.get("title") or meta.get("description") or post_title),
                        "uploader": uploader,
                    })
        return (items, "" if items else "Öğe bulunamadı")

    @staticmethod
    def _populate_item_thumbs(items: list[dict[str, Any]], max_fetch: int = 12) -> None:
        targets = [it for it in items[:max_fetch] if it.get("thumbUrl") and not it.get("thumbDataUrl")]
        if not targets:
            return
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futs = {pool.submit(_fetch_thumb_data_url, str(it["thumbUrl"])): it for it in targets}
            for fut, it in futs.items():
                try:
                    data_url = fut.result(timeout=6)
                    if data_url:
                        it["thumbDataUrl"] = data_url
                except Exception:
                    pass

    @staticmethod
    def _compute_modes(has_photos: bool, has_video: bool, has_audio_only: bool, platform: str) -> tuple[list[str], str]:
        modes: list[str] = []
        if has_photos:
            modes.append("photos")
        if has_video:
            modes.append("video")
        if has_video or has_audio_only:
            modes.append("audio")
        if platform == "youtube" or has_video:
            modes.append("thumbnail")
        if not modes:
            modes = ["video", "audio"]
        # Fotoğraf varsa varsayılan Fotoğraf; değilse ilk mevcut seçenek
        suggested = "photos" if "photos" in modes else modes[0]
        return modes, suggested

    @staticmethod
    def _clean_items(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        keys = ("id", "kind", "label", "width", "height", "thumbUrl", "thumbDataUrl", "durationSec")
        return [{k: v for k, v in it.items() if k in keys} for it in raw_items]

    def _inspect_instagram_embed(self, url: str) -> WebMediaProbe | None:
        """Herkese açık Instagram gönderilerinde embed sayfasından görsel/meta verisi çıkarır."""
        parsed = urllib.parse.urlparse(url)
        m = re.search(r"/(?:p|reel|reels)/([A-Za-z0-9_-]+)", parsed.path)
        if not m:
            return None
        shortcode = m.group(1)
        embed_url = f"https://www.instagram.com/p/{shortcode}/embed/captioned/"
        try:
            req = urllib.request.Request(
                embed_url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    ),
                    "Accept-Language": "en-US,en;q=0.9",
                },
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                html_text = resp.read(2 * 1024 * 1024).decode("utf-8", errors="replace")
        except Exception:
            return None

        photo_urls: list[str] = []
        seen: set[str] = set()

        def _add_url(raw_u: str) -> None:
            u = raw_u.replace("\\/", "/").replace("\\u0026", "&").replace("&amp;", "&").strip()
            if not u.startswith("https://"):
                return
            host = (urllib.parse.urlparse(u).hostname or "").lower()
            if not _host_matches(host, TRUSTED_IG_CDN_SUFFIXES):
                return
            if "s150x150" in u or "s320x320" in u or "/t51.2885-19/" in u:
                return
            if u not in seen:
                seen.add(u)
                photo_urls.append(u)

        for match in re.findall(r'"display_url"\s*:\s*"(https:[^"]+)"', html_text):
            _add_url(match)
        if not photo_urls:
            for match in re.findall(r'<img[^>]+class="[^"]*EmbeddedMediaImage[^"]*"[^>]+src="([^"]+)"', html_text):
                _add_url(match)
        if not photo_urls:
            return None

        items: list[dict[str, Any]] = []
        for idx, purl in enumerate(photo_urls[:50], start=1):
            items.append({
                "id": idx,
                "kind": "photo",
                "label": f"{idx}. Öğe · Fotoğraf",
                "width": 0,
                "height": 0,
                "thumbUrl": purl,
                "thumbDataUrl": "",
                "durationSec": 0,
            })
        self._populate_item_thumbs(items)
        user_m = re.search(r'"username"\s*:\s*"([^"]+)"', html_text)
        uploader = user_m.group(1) if user_m else ""
        first_thumb = str(items[0].get("thumbDataUrl") or items[0].get("thumbUrl") or "")
        return WebMediaProbe(
            title="Instagram Gönderisi",
            uploader=f"@{uploader}" if uploader else "",
            duration_sec=0,
            available_heights=[],
            thumbnail_url=first_thumb,
            platform="instagram",
            platform_label="Instagram",
            has_video=False,
            photo_count=len(items),
            suggested_mode="photos",
            available_modes=["photos"],
            items=self._clean_items(items),
            quality_options=[],
            attempted=[{"engine": "instagram-embed", "status": "ok", "detail": f"{len(items)} öğe bulundu"}],
        )

    def probe_url(self, url: str, cookies_browser: str = "none") -> WebMediaProbe:
        clean_url = validate_public_url(url)
        platform, platform_label = detect_social_platform(clean_url)
        attempted: list[dict[str, str]] = []

        if platform == "image":
            fname = Path(urllib.parse.urlparse(clean_url).path).name or "Görsel"
            thumb_data = _fetch_thumb_data_url(clean_url)
            return WebMediaProbe(
                title=fname,
                uploader=urllib.parse.urlparse(clean_url).hostname or "",
                duration_sec=0,
                available_heights=[],
                thumbnail_url=thumb_data or clean_url,
                platform="image",
                platform_label=platform_label,
                has_video=False,
                photo_count=1,
                suggested_mode="photos",
                available_modes=["photos"],
                items=[{
                    "id": 1,
                    "kind": "photo",
                    "label": "1. Öğe · Fotoğraf",
                    "width": 0,
                    "height": 0,
                    "thumbUrl": clean_url,
                    "thumbDataUrl": thumb_data,
                    "durationSec": 0,
                }],
                quality_options=[],
                attempted=[{"engine": "direct", "status": "ok", "detail": "Doğrudan görsel"}],
            )

        prefer_gdl_first = platform == "pinterest" or (platform == "tiktok" and "/photo/" in clean_url.lower())
        if prefer_gdl_first:
            gdl_items, gdl_err = self._inspect_with_gallery_dl(clean_url, cookies_browser)
            if gdl_items:
                attempted.append({"engine": "gallery-dl", "status": "ok", "detail": f"{len(gdl_items)} öğe bulundu"})
                self._populate_item_thumbs(gdl_items)
                photo_count = sum(1 for it in gdl_items if it["kind"] == "photo")
                has_video = any(it["kind"] == "video" for it in gdl_items)
                modes, suggested = self._compute_modes(photo_count > 0, has_video, False, platform)
                first_title = next((it.get("title", "") for it in gdl_items if it.get("title")), "") or f"{platform_label} Gönderisi"
                first_uploader = next((it.get("uploader", "") for it in gdl_items if it.get("uploader")), "")
                first_thumb = next((it.get("thumbDataUrl") or it.get("thumbUrl") or "" for it in gdl_items), "")
                return WebMediaProbe(
                    title=first_title[:120],
                    uploader=first_uploader,
                    duration_sec=0,
                    available_heights=[],
                    thumbnail_url=first_thumb,
                    platform=platform,
                    platform_label=platform_label,
                    has_video=has_video,
                    photo_count=photo_count,
                    suggested_mode=suggested,
                    available_modes=modes,
                    items=self._clean_items(gdl_items),
                    quality_options=[],
                    attempted=attempted,
                )
            attempted.append({
                "engine": "gallery-dl",
                "status": "fail",
                "detail": classify_download_error(gdl_err)["code"] if gdl_err else "empty",
            })

        is_multi_candidate = platform in ("instagram", "tiktok", "twitter", "pinterest", "reddit")
        cmd = self._ytdlp_base(cookies_browser) + ["--dump-single-json", "--skip-download"]
        if is_multi_candidate:
            cmd.extend(["--yes-playlist", "--playlist-end", "51", "--ignore-no-formats-error"])
        else:
            cmd.append("--no-playlist")
        cmd.append(clean_url)

        rc, out, err = self._run_subprocess(cmd, timeout=30)

        # Windows'ta Chrome/Edge çerezleri DPAPI kilitli olduğunda otomatik çerezsiz tekrar dene
        if (rc != 0 or not out.strip()) and cookies_browser != "none" and _is_cookie_db_error(err):
            attempted.append({"engine": f"yt-dlp ({cookies_browser})", "status": "fail", "detail": "cookie_locked"})
            cmd_no_cookie = self._ytdlp_base("none") + ["--dump-single-json", "--skip-download"]
            if is_multi_candidate:
                cmd_no_cookie.extend(["--yes-playlist", "--playlist-end", "51", "--ignore-no-formats-error"])
            else:
                cmd_no_cookie.append("--no-playlist")
            cmd_no_cookie.append(clean_url)
            rc, out, err = self._run_subprocess(cmd_no_cookie, timeout=30)

        if rc != 0 or not out.strip():
            yt_cls = classify_download_error(err)
            attempted.append({"engine": "yt-dlp", "status": "fail", "detail": yt_cls["code"]})
            if not prefer_gdl_first and platform != "youtube":
                gdl_items, gdl_err = self._inspect_with_gallery_dl(clean_url, cookies_browser)
                if gdl_items:
                    attempted.append({"engine": "gallery-dl", "status": "ok", "detail": f"{len(gdl_items)} öğe bulundu"})
                    self._populate_item_thumbs(gdl_items)
                    photo_count = sum(1 for it in gdl_items if it["kind"] == "photo")
                    has_video = any(it["kind"] == "video" for it in gdl_items)
                    modes, suggested = self._compute_modes(photo_count > 0, has_video, False, platform)
                    first_title = next((it.get("title", "") for it in gdl_items if it.get("title")), "") or f"{platform_label} Gönderisi"
                    first_uploader = next((it.get("uploader", "") for it in gdl_items if it.get("uploader")), "")
                    first_thumb = next((it.get("thumbDataUrl") or it.get("thumbUrl") or "" for it in gdl_items), "")
                    return WebMediaProbe(
                        title=first_title[:120],
                        uploader=first_uploader,
                        duration_sec=0,
                        available_heights=[],
                        thumbnail_url=first_thumb,
                        platform=platform,
                        platform_label=platform_label,
                        has_video=has_video,
                        photo_count=photo_count,
                        suggested_mode=suggested,
                        available_modes=modes,
                        items=self._clean_items(gdl_items),
                        quality_options=[],
                        attempted=attempted,
                    )
                gdl_cls = classify_download_error(gdl_err)
                attempted.append({"engine": "gallery-dl", "status": "fail", "detail": gdl_cls["code"]})
                if platform == "instagram":
                    ig_probe = self._inspect_instagram_embed(clean_url)
                    if ig_probe is not None:
                        return ig_probe
                chosen_raw = err if yt_cls["code"] != "unknown" else (gdl_err or err)
            else:
                chosen_raw = err
            cls_info = classify_download_error(chosen_raw)
            _append_web_log("probe_fail", platform, cookies_browser, cls_info["code"], chosen_raw)
            raise WebDownloadError(chosen_raw, attempted=attempted, classified=cls_info)

        attempted.append({"engine": "yt-dlp", "status": "ok", "detail": "Meta verisi okundu"})
        data = json.loads(out)
        entries = data.get("entries") if isinstance(data.get("entries"), list) else [data]
        heights_set: set[int] = set()
        items: list[dict[str, Any]] = []
        photo_count = 0
        has_video = False
        has_audio_only = False

        for idx, entry in enumerate(entries[:50], start=1):
            if not isinstance(entry, dict):
                continue
            if _is_ytdlp_video_entry(entry):
                has_video = True
                ew, eh = 0, 0
                for fmt in entry.get("formats", []):
                    if isinstance(fmt, dict) and isinstance(fmt.get("height"), int) and fmt["height"] > 0:
                        heights_set.add(int(fmt["height"]))
                        eh = max(eh, int(fmt["height"]))
                    if isinstance(fmt, dict) and isinstance(fmt.get("width"), int) and fmt["width"] > 0:
                        ew = max(ew, int(fmt["width"]))
                ethumb = str(entry.get("thumbnail") or "")
                if not ethumb:
                    ig_best = _best_ig_thumbnail_url(entry)
                    ethumb = ig_best[0] if ig_best else ""
                items.append({
                    "id": idx,
                    "kind": "video",
                    "label": f"{idx}. Öğe · Video" if len(entries) > 1 else "Video",
                    "width": ew,
                    "height": eh,
                    "thumbUrl": ethumb,
                    "thumbDataUrl": "",
                    "durationSec": int(entry.get("duration") or 0),
                })
            else:
                ig_best = _best_ig_thumbnail_url(entry)
                if ig_best or platform in ("instagram", "tiktok", "twitter", "pinterest"):
                    photo_count += 1
                    w, h = (ig_best[1], ig_best[2]) if ig_best else (0, 0)
                    turl = ig_best[0] if ig_best else str(entry.get("thumbnail") or "")
                    items.append({
                        "id": idx,
                        "kind": "photo",
                        "label": f"{idx}. Öğe · Fotoğraf",
                        "width": w,
                        "height": h,
                        "thumbUrl": turl,
                        "thumbDataUrl": "",
                        "durationSec": 0,
                    })
                elif str(entry.get("vcodec") or "") == "none":
                    has_audio_only = True

        # If yt-dlp returned no carousel photos on Instagram /p/ or TikTok /photo/, double-check gallery-dl
        if photo_count == 0 and is_multi_candidate and not has_video:
            gdl_items, _ = self._inspect_with_gallery_dl(clean_url, cookies_browser)
            if gdl_items:
                attempted.append({"engine": "gallery-dl", "status": "ok", "detail": f"{len(gdl_items)} öğe bulundu"})
                items = gdl_items
                photo_count = sum(1 for it in items if it["kind"] == "photo")
                has_video = any(it["kind"] == "video" for it in items)

        self._populate_item_thumbs(items)

        duration_sec = int(data.get("duration") or 0)
        quality_options = _extract_quality_options([e for e in entries[:50] if isinstance(e, dict)], duration_sec)
        heights = sorted(heights_set, reverse=True)
        modes, suggested = self._compute_modes(photo_count > 0, has_video, has_audio_only, platform)
        title = str(data.get("title") or f"{platform_label} Medyası")[:120]
        uploader = str(data.get("uploader") or data.get("channel") or data.get("uploader_id") or "")
        thumb = str(data.get("thumbnail") or "")
        if not thumb and items:
            thumb = str(items[0].get("thumbDataUrl") or items[0].get("thumbUrl") or "")
        elif thumb and not thumb.startswith("data:"):
            thumb_data = _fetch_thumb_data_url(thumb)
            if thumb_data:
                thumb = thumb_data

        return WebMediaProbe(
            title=title,
            uploader=uploader,
            duration_sec=duration_sec,
            available_heights=heights,
            thumbnail_url=thumb,
            platform=platform,
            platform_label=platform_label,
            has_video=has_video,
            photo_count=photo_count,
            suggested_mode=suggested,
            available_modes=modes,
            items=self._clean_items(items),
            quality_options=quality_options,
            attempted=attempted,
        )

    def _download_with_gallery_dl(
        self,
        url: str,
        out_dir: Path,
        cookies_browser: str = "none",
        selected_items: list[int] | None = None,
    ) -> tuple[list[Path], str]:
        gdl_info = self._tc.find("gallery-dl")
        if not gdl_info.available or gdl_info.path is None:
            return ([], "")
        before = {p.resolve() for p in out_dir.rglob("*") if p.is_file()}
        clean_sel = sorted({int(i) for i in selected_items if int(i) > 0}) if selected_items else []
        range_arg = ",".join(str(i) for i in clean_sel) if clean_sel else "1-50"
        cmd = [
            str(gdl_info.path),
            "--no-part",
            "--retries",
            "2",
            "--range",
            range_arg,
            "-D",
            str(out_dir),
            *self._cookie_args(cookies_browser),
            url,
        ]
        rc, _, err = self._run_subprocess(cmd, timeout=90)
        collected: list[Path] = []
        for f in sorted(out_dir.rglob("*")):
            if not f.is_file() or f.resolve() in before or f.stat().st_size == 0:
                continue
            if f.parent != out_dir:
                dest = out_dir / f.name
                idx = 2
                while dest.exists():
                    dest = out_dir / f"{f.stem}_{idx}{f.suffix}"
                    idx += 1
                shutil.move(str(f), str(dest))
                f = dest
            collected.append(f)
        return (collected, "" if rc == 0 else err)

    def _download_photos(
        self,
        url: str,
        platform: str,
        out_dir: Path,
        cookies_browser: str = "none",
        selected_items: list[int] | None = None,
    ) -> list[Path]:
        if platform == "image":
            return [download_direct_image(url, out_dir, name_prefix="Gorsel")]

        gdl_files, gdl_err = self._download_with_gallery_dl(url, out_dir, cookies_browser, selected_items)
        img_files = [f for f in gdl_files if f.suffix.lower() in IMAGE_EXTS]
        if img_files:
            return img_files

        # Fallback for Instagram using yt-dlp JSON full-res CDN thumbnail extraction
        if platform == "instagram":
            cmd = self._ytdlp_base(cookies_browser) + [
                "--yes-playlist",
                "--playlist-end",
                "51",
                "--ignore-no-formats-error",
                "--skip-download",
                "--dump-single-json",
                url,
            ]
            rc, out, yt_err = self._run_subprocess(cmd, timeout=30)
            if rc == 0 and out.strip():
                data = json.loads(out)
                entries = data.get("entries") if isinstance(data.get("entries"), list) else [data]
                sel_set = set(selected_items) if selected_items else None
                downloaded: list[Path] = []
                video_only = True
                for idx, entry in enumerate(entries[:50], start=1):
                    if _is_ytdlp_video_entry(entry):
                        continue
                    video_only = False
                    if sel_set is not None and idx not in sel_set:
                        continue
                    best = _best_ig_thumbnail_url(entry) if isinstance(entry, dict) else None
                    if best:
                        downloaded.append(download_direct_image(best[0], out_dir, name_prefix=f"Instagram_{idx:02d}"))
                if downloaded:
                    return downloaded
                if video_only and entries:
                    raise WebDownloadError("Bu gönderi video içeriyor. İndirmek için Video veya Ses · MP3 seçin.")
                if yt_err:
                    cls_info = classify_download_error(yt_err)
                    _append_web_log("download_fail", platform, cookies_browser, cls_info["code"], yt_err)
                    raise WebDownloadError(
                        yt_err,
                        attempted=[
                            {"engine": "gallery-dl", "status": "fail", "detail": classify_download_error(gdl_err)["code"] if gdl_err else "empty"},
                            {"engine": "yt-dlp", "status": "fail", "detail": cls_info["code"]},
                        ],
                        classified=cls_info,
                    )
            # Son çare: Instagram embed üzerinden açık fotoğrafları indir
            ig_probe = self._inspect_instagram_embed(url)
            if ig_probe is not None and ig_probe.items:
                sel_set = set(selected_items) if selected_items else None
                downloaded_embed: list[Path] = []
                for it in ig_probe.items:
                    idx = int(it.get("id") or 0)
                    if sel_set is not None and idx not in sel_set:
                        continue
                    turl = str(it.get("thumbUrl") or "")
                    if turl:
                        downloaded_embed.append(download_direct_image(turl, out_dir, name_prefix=f"Instagram_{idx:02d}"))
                if downloaded_embed:
                    return downloaded_embed

        raw_err = gdl_err or "İndirilebilir fotoğraf bulunamadı. Gönderinin Video / Reels olup olmadığını kontrol edin."
        cls_info = classify_download_error(raw_err)
        _append_web_log("download_fail", platform, cookies_browser, cls_info["code"], raw_err)
        raise WebDownloadError(
            raw_err,
            attempted=[{"engine": "gallery-dl", "status": "fail", "detail": cls_info["code"]}],
            classified=cls_info,
        )

    def download(
        self,
        url: str,
        out_dir: Path,
        mode: str = "video",  # "video" | "audio" | "photos" | "thumbnail"
        max_height: int | None = None,
        audio_only: bool = False,
        cookies_browser: str = "none",
        selected_items: list[int] | None = None,
    ) -> list[Path]:
        if audio_only:
            mode = "audio"
        clean_url = validate_public_url(url)
        platform, _ = detect_social_platform(clean_url)
        out_dir.mkdir(parents=True, exist_ok=True)

        if mode == "photos":
            return self._download_photos(
                clean_url,
                platform,
                out_dir,
                cookies_browser=cookies_browser,
                selected_items=selected_items,
            )

        before = set(out_dir.iterdir())
        cmd = self._ytdlp_base(cookies_browser) + [
            "--windows-filenames",
            "--trim-filenames",
            "150",
            "-o",
            str(out_dir / "%(title).80B [%(id)s].%(ext)s"),
        ]

        # On Instagram /p/ posts or explicit item selection, filter to video items cleanly
        playlist_items = list(selected_items) if selected_items else None
        if platform == "instagram" and "/p/" in clean_url.lower() and not playlist_items:
            meta_cmd = self._ytdlp_base(cookies_browser) + [
                "--yes-playlist",
                "--playlist-end",
                "51",
                "--ignore-no-formats-error",
                "--skip-download",
                "--dump-single-json",
                clean_url,
            ]
            mrc, mout, _ = self._run_subprocess(meta_cmd, timeout=25)
            if mrc == 0 and mout.strip():
                vid_ids = extract_instagram_video_items(mout)
                if vid_ids is not None:
                    if not vid_ids:
                        raise ValueError("Bu gönderide video yok. Fotoğrafları indirmek için Fotoğraf seçin.")
                    playlist_items = vid_ids

        if playlist_items:
            playlist_items = sorted({int(i) for i in playlist_items if int(i) > 0})
        if playlist_items:
            cmd.extend(["--yes-playlist", "--playlist-items", ",".join(str(i) for i in playlist_items)])
        else:
            cmd.append("--no-playlist")

        if mode == "audio":
            cmd.extend(["-f", "bestaudio/best", "-x", "--audio-format", "mp3", "--audio-quality", "0"])
        elif mode == "thumbnail":
            cmd.extend(["--skip-download", "--write-thumbnail", "--convert-thumbnails", "png"])
        else:
            fmt_sel = self.build_format_selector(max_height)
            cmd.extend(["-f", fmt_sel, "--merge-output-format", "mp4", "--remux-video", "mp4"])

        cmd.extend(["--", clean_url])

        rc, _, err = self._run_subprocess(cmd, timeout=300)
        if rc != 0 and cookies_browser != "none" and _is_cookie_db_error(err):
            cmd_no_cookie = self._ytdlp_base("none") + cmd[len(self._ytdlp_base(cookies_browser)):]
            rc, _, err = self._run_subprocess(cmd_no_cookie, timeout=300)
        if rc != 0:
            cls_info = classify_download_error(err)
            _append_web_log("download_fail", platform, cookies_browser, cls_info["code"], err)
            raise WebDownloadError(
                err,
                attempted=[{"engine": "yt-dlp", "status": "fail", "detail": cls_info["code"]}],
                classified=cls_info,
            )

        after = [p for p in out_dir.iterdir() if p not in before and p.is_file() and p.stat().st_size > 0]
        if not after:
            _append_web_log("download_empty", platform, cookies_browser, "no_media", "Boş çıktı")
            raise WebDownloadError("İndirilebilir medya dosyası elde edilemedi.")
        return sorted(after)

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from muta.engines.image_engine import FORMAT_MAP, ImageEngine


@dataclass
class RelightNode:
    enabled: bool = False
    x: float = 0.5  # normalized [0..1]
    y: float = 0.35
    color: str = "#ffffff"
    brightness: float = 0.65  # 0..1.5
    softness: float = 0.55  # 0.1..1.2


@dataclass
class PhotoEditState:
    # Crop & Transform
    rotate_deg: int = 0
    flip_h: bool = False
    flip_v: bool = False
    straighten_deg: float = 0.0  # -45..+45
    crop_norm: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)  # x1, y1, x2, y2

    # Auto & Color/Light
    auto_enhance: float = 0.0  # 0..1
    brightness: float = 0.0  # -100..+100
    exposure: float = 0.0  # -100..+100
    contrast: float = 0.0  # -100..+100
    highlights: float = 0.0  # -100..+100
    shadows: float = 0.0  # -100..+100
    saturation: float = 0.0  # -100..+100
    warmth: float = 0.0  # -100..+100
    sharpness: float = 0.0  # 0..100
    vignette: float = 0.0  # 0..100

    # Relight (2.5D Normal Map + up to 3 draggable lights)
    relight_preset: str = "original"
    relight_intensity: float = 0.0  # 0..1
    lights: list[RelightNode] = field(
        default_factory=lambda: [
            RelightNode(enabled=True, x=0.28, y=0.28, color="#fff4e0", brightness=0.85, softness=0.65),
            RelightNode(enabled=False, x=0.75, y=0.35, color="#93c5fd", brightness=0.60, softness=0.70),
            RelightNode(enabled=False, x=0.50, y=0.75, color="#f472b6", brightness=0.50, softness=0.75),
        ]
    )

    # Filter / Style preset
    filter_id: str = "original"
    filter_strength: float = 1.0  # 0..1

    # Background & Mask
    bg_mode: str = "none"  # "none" | "remove" | "blur" | "color" | "image"
    bg_color: str = "#111827"
    bg_blur_radius: int = 18
    bg_image_path: str = ""
    bg_padding_pct: int = 0
    bg_radius_px: int = 0

    # Censor boxes [{"box_norm": (x1,y1,x2,y2), "mode": "blur"|"pixelate"|"black", "strength": 20}]
    censor_regions: list[dict[str, Any]] = field(default_factory=list)

    # Vector markup strokes [{"tool": "pen"|"highlighter", "color": "#60a5e8", "width": 4, "points": [(nx,ny), ...]}]
    markup_strokes: list[dict[str, Any]] = field(default_factory=list)

    # Optional export upscale
    upscale_2x: bool = False


FILTER_PRESETS: list[tuple[str, str]] = [
    ("original", "Orijinal"),
    ("vivid", "Canlı"),
    ("cinematic", "Sinematik"),
    ("golden", "Altın"),
    ("film", "Film"),
    ("vintage", "Vintage"),
    ("cool_light", "Soğuk Işık"),
    ("warm_contrast", "Sıcak Kontrast"),
    ("calm", "Sakin"),
    ("dramatic", "Dramatik"),
    ("bw", "Siyah-Beyaz"),
    ("bw_high", "Kontrast SB"),
]

RELIGHT_PRESETS: dict[str, tuple[str, float, list[tuple[bool, float, float, str, float, float]]]] = {
    "original": ("Orijinal", 0.0, []),
    "softbox": ("Softbox", 0.65, [
        (True, 0.50, 0.22, "#fff9f0", 0.90, 0.85),
        (True, 0.22, 0.55, "#e0f2fe", 0.45, 0.90),
        (False, 0.78, 0.55, "#ffffff", 0.35, 0.80),
    ]),
    "classic": ("Portre", 0.75, [
        (True, 0.26, 0.26, "#ffedd5", 0.95, 0.65),
        (True, 0.78, 0.42, "#bfdbfe", 0.40, 0.80),
        (False, 0.50, 0.80, "#ffffff", 0.25, 0.75),
    ]),
    "dramatic": ("Dramatik", 0.85, [
        (True, 0.18, 0.30, "#fde68a", 1.15, 0.40),
        (False, 0.82, 0.35, "#60a5e8", 0.30, 0.50),
        (False, 0.50, 0.80, "#ffffff", 0.20, 0.60),
    ]),
    "golden": ("Altın Saat", 0.80, [
        (True, 0.82, 0.32, "#fb923c", 1.10, 0.62),
        (True, 0.20, 0.58, "#fef08a", 0.45, 0.85),
        (False, 0.50, 0.20, "#fdba74", 0.30, 0.75),
    ]),
    "cyberpunk": ("Siber", 0.90, [
        (True, 0.16, 0.36, "#ec4899", 1.15, 0.55),
        (True, 0.84, 0.36, "#38bdf8", 1.15, 0.55),
        (True, 0.50, 0.18, "#818cf8", 0.40, 0.75),
    ]),
}


def _hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    c = (hex_color or "#ffffff").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return (1.0, 1.0, 1.0)
    try:
        return (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0)
    except ValueError:
        return (1.0, 1.0, 1.0)


def _hex_to_rgb255(hex_color: str) -> tuple[int, int, int]:
    r, g, b = _hex_to_rgb01(hex_color)
    return (int(r * 255), int(g * 255), int(b * 255))


def _inscribed_crop_ratio(w: int, h: int, angle_deg: float) -> float:
    """Straighten dönüşü sonrası boş köşe üçgeni bırakmayan içe oturan dikdörtgen oranı."""
    rad = abs(math.radians(angle_deg))
    if rad < 1e-4:
        return 1.0
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    if w <= h:
        scale = w / max(1e-5, w * cos_a + h * sin_a)
    else:
        scale = h / max(1e-5, h * cos_a + w * sin_a)
    return max(0.35, min(1.0, scale))


def compute_normal_map(rgb_arr: np.ndarray) -> np.ndarray:
    """Hızlı ve önbelleklenebilir 2.5B yüzey normal haritası (Nx, Ny, Nz) [-1..1]."""
    lum = (
        0.299 * rgb_arr[..., 0]
        + 0.587 * rgb_arr[..., 1]
        + 0.114 * rgb_arr[..., 2]
    ).astype(np.float32)
    h, w = lum.shape
    # Smooth gradient via finite differences
    gx = np.zeros_like(lum)
    gy = np.zeros_like(lum)
    gx[:, 1:-1] = (lum[:, 2:] - lum[:, :-2]) * 1.8
    gy[1:-1, :] = (lum[2:, :] - lum[:-2, :]) * 1.8

    # Subtle dome curvature so portraits respond naturally to side lights
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx = (xx / max(1.0, w - 1.0)) * 2.0 - 1.0
    cy = (yy / max(1.0, h - 1.0)) * 2.0 - 1.0

    nx = -gx + cx * 0.45
    ny = -gy + cy * 0.45
    nz = np.ones_like(lum) * 0.85
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    return np.stack([nx / norm, ny / norm, nz / norm], axis=-1)


def apply_relight(
    rgb: np.ndarray,
    normal_map: np.ndarray,
    lights: list[RelightNode],
    intensity: float,
) -> np.ndarray:
    if intensity <= 1e-3 or not any(lt.enabled for lt in lights):
        return rgb
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx_p = xx / max(1.0, w - 1.0)
    ny_p = yy / max(1.0, h - 1.0)

    light_accum = np.zeros((h, w, 3), dtype=np.float32)
    for lt in lights:
        if not lt.enabled:
            continue
        dx = lt.x - nx_p
        dy = lt.y - ny_p
        dz = np.full_like(dx, 0.35 + lt.softness * 0.45)
        dist2 = dx * dx + dy * dy + dz * dz
        dist = np.sqrt(dist2) + 1e-6
        ndotl = np.clip(
            (normal_map[..., 0] * dx + normal_map[..., 1] * dy + normal_map[..., 2] * dz) / dist,
            0.0,
            1.0,
        )
        radius = max(0.25, lt.softness * 1.15)
        falloff = np.exp(-((dx * dx + dy * dy) / (radius * radius)))
        contrib = ndotl * falloff * lt.brightness
        cr, cg, cb = _hex_to_rgb01(lt.color)
        light_accum[..., 0] += contrib * cr
        light_accum[..., 1] += contrib * cg
        light_accum[..., 2] += contrib * cb

    # Subtle ambient reduction + additive colored key lighting
    base = rgb * (1.0 - 0.22 * intensity)
    lit = base + (rgb * 0.65 + 0.14) * light_accum * intensity
    return np.clip(lit, 0.0, 1.0)


def apply_filter_preset(rgb: np.ndarray, filter_id: str, strength: float) -> np.ndarray:
    fid = (filter_id or "original").lower()
    if fid == "original" or strength <= 1e-3:
        return rgb
    s = max(0.0, min(1.0, float(strength)))
    out = rgb.copy()
    lum = (0.299 * out[..., 0] + 0.587 * out[..., 1] + 0.114 * out[..., 2])[..., None]

    if fid == "vivid":
        out = lum + (out - lum) * 1.38
        out = (out - 0.5) * 1.12 + 0.5
    elif fid == "cinematic":
        # Teal shadows, warm highlights
        out = (out - 0.5) * 1.18 + 0.5
        out = lum + (out - lum) * 0.88
        out[..., 0] += (out[..., 0] - 0.35) * 0.10
        out[..., 2] += (0.55 - out[..., 2]) * 0.10
    elif fid == "golden":
        out[..., 0] *= 1.10
        out[..., 1] *= 1.03
        out[..., 2] *= 0.85
        out = (out - 0.5) * 1.08 + 0.5
    elif fid == "film":
        # Faded lifted blacks + gentle contrast
        out = out * 0.90 + 0.055
        out[..., 0] *= 1.03
        out[..., 2] *= 0.96
    elif fid == "vintage":
        r = out[..., 0] * 0.393 + out[..., 1] * 0.769 + out[..., 2] * 0.189
        g = out[..., 0] * 0.349 + out[..., 1] * 0.686 + out[..., 2] * 0.168
        b = out[..., 0] * 0.272 + out[..., 1] * 0.534 + out[..., 2] * 0.131
        out = np.stack([r, g, b], axis=-1) * 0.88 + 0.04
    elif fid == "cool_light":
        out[..., 0] *= 0.93
        out[..., 2] *= 1.10
        out = out * 1.05
    elif fid == "warm_contrast":
        out[..., 0] *= 1.08
        out[..., 2] *= 0.90
        out = (out - 0.5) * 1.24 + 0.5
    elif fid == "calm":
        out = lum + (out - lum) * 0.72
        out = out * 0.96 + 0.03
    elif fid == "dramatic":
        out = (out - 0.5) * 1.38 + 0.48
        out = lum + (out - lum) * 0.85
    elif fid == "bw":
        out = np.repeat(lum, 3, axis=-1)
        out = (out - 0.5) * 1.10 + 0.5
    elif fid == "bw_high":
        out = np.repeat(lum, 3, axis=-1)
        out = (out - 0.5) * 1.48 + 0.5

    out = np.clip(out, 0.0, 1.0)
    return np.clip(rgb * (1.0 - s) + out * s, 0.0, 1.0)


def compute_auto_enhance_params(rgb: np.ndarray) -> tuple[float, float, np.ndarray]:
    lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    p2, p98 = np.percentile(lum, [2, 98])
    lo = float(p2)
    hi = float(p98) if (p98 - p2) > 0.08 else lo + 0.92
    means = rgb.mean(axis=(0, 1))
    gray = float(means.mean())
    wb = np.clip(gray / (means + 1e-5), 0.88, 1.14).astype(np.float32)
    return lo, hi, wb


def render_photo_studio(
    base_img: Image.Image,
    state: PhotoEditState,
    cached_normal: np.ndarray | None = None,
    cached_matte: Image.Image | None = None,
    for_export: bool = False,
) -> Image.Image:
    """Tahribatsız PhotoEditState boru hattı (önizleme ve tam çözünürlüklü çıktı için ortak)."""
    work = ImageOps.exif_transpose(base_img).convert("RGBA")

    # 1. Rotate / Flip / Straighten (auto-inscribed rect removes black corners)
    rot = state.rotate_deg % 360
    if rot:
        work = work.rotate(-rot, expand=True, resample=Image.Resampling.BICUBIC)
    if state.flip_h:
        work = ImageOps.mirror(work)
    if state.flip_v:
        work = ImageOps.flip(work)
    if abs(state.straighten_deg) > 0.05:
        ow, oh = work.size
        work = work.rotate(-state.straighten_deg, expand=False, resample=Image.Resampling.BICUBIC)
        scale = _inscribed_crop_ratio(ow, oh, state.straighten_deg)
        nw = max(4, int(ow * scale))
        nh = max(4, int(oh * scale))
        cx, cy = ow // 2, oh // 2
        work = work.crop((cx - nw // 2, cy - nh // 2, cx + nw // 2, cy + nh // 2))

    # 2. Crop normalized rect
    x1n, y1n, x2n, y2n = state.crop_norm
    if (x2n - x1n) < 0.999 or (y2n - y1n) < 0.999:
        cw, ch = work.size
        x1 = max(0, min(int(round(x1n * cw)), cw - 2))
        y1 = max(0, min(int(round(y1n * ch)), ch - 2))
        x2 = max(x1 + 2, min(int(round(x2n * cw)), cw))
        y2 = max(y1 + 2, min(int(round(y2n * ch)), ch))
        work = work.crop((x1, y1, x2, y2))

    # 3. Single-pass float32 color/light adjustments + AutoEnhance + Relight + Filter
    alpha = work.getchannel("A")
    rgb_u8 = np.asarray(work.convert("RGB"), dtype=np.uint8)
    rgb = rgb_u8.astype(np.float32) / 255.0

    if state.auto_enhance > 1e-3:
        lo, hi, wb = compute_auto_enhance_params(rgb)
        enhanced = np.clip((rgb - lo) / max(0.05, hi - lo), 0.0, 1.0)
        enhanced = np.clip(enhanced * wb[None, None, :], 0.0, 1.0)
        ae = max(0.0, min(1.0, state.auto_enhance))
        rgb = rgb * (1.0 - ae) + enhanced * ae

    if abs(state.exposure) > 0.5:
        gain = 2.0 ** (state.exposure / 65.0)
        rgb = np.clip(rgb * gain, 0.0, 1.0)

    if abs(state.brightness) > 0.5:
        rgb = np.clip(rgb + (state.brightness / 220.0), 0.0, 1.0)

    if abs(state.contrast) > 0.5:
        cf = 1.0 + (state.contrast / 100.0) * 0.75
        rgb = np.clip((rgb - 0.5) * cf + 0.5, 0.0, 1.0)

    if abs(state.highlights) > 0.5 or abs(state.shadows) > 0.5:
        lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
        if abs(state.shadows) > 0.5:
            sh_mask = np.clip(1.0 - lum * 1.8, 0.0, 1.0)[..., None]
            rgb = np.clip(rgb + sh_mask * (state.shadows / 240.0), 0.0, 1.0)
        if abs(state.highlights) > 0.5:
            hi_mask = np.clip((lum - 0.45) * 1.8, 0.0, 1.0)[..., None]
            rgb = np.clip(rgb + hi_mask * (state.highlights / 240.0), 0.0, 1.0)

    if abs(state.saturation) > 0.5:
        lum = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2])[..., None]
        sat = max(0.0, 1.0 + state.saturation / 100.0)
        rgb = np.clip(lum + (rgb - lum) * sat, 0.0, 1.0)

    if abs(state.warmth) > 0.5:
        shift = (state.warmth / 100.0) * 0.12
        rgb[..., 0] = np.clip(rgb[..., 0] + shift, 0.0, 1.0)
        rgb[..., 2] = np.clip(rgb[..., 2] - shift, 0.0, 1.0)

    if state.relight_intensity > 1e-3 and any(lt.enabled for lt in state.lights):
        nmap = cached_normal
        if nmap is None or nmap.shape[:2] != rgb.shape[:2]:
            nmap = compute_normal_map(rgb)
        rgb = apply_relight(rgb, nmap, state.lights, state.relight_intensity)

    rgb = apply_filter_preset(rgb, state.filter_id, state.filter_strength)

    if state.vignette > 0.5:
        h, w = rgb.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        dx = (xx / max(1.0, w - 1.0)) * 2.0 - 1.0
        dy = (yy / max(1.0, h - 1.0)) * 2.0 - 1.0
        r2 = dx * dx + dy * dy
        vig = np.clip(1.0 - (state.vignette / 100.0) * 0.55 * np.maximum(0.0, r2 - 0.25), 0.25, 1.0)
        rgb = rgb * vig[..., None]

    out_im = Image.fromarray((np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8), mode="RGB")

    if state.sharpness > 0.5:
        out_im = ImageEnhance.Sharpness(out_im).enhance(1.0 + (state.sharpness / 100.0) * 1.4)

    out_rgba = out_im.convert("RGBA")
    out_rgba.putalpha(alpha)

    # 4. Background removal / blur / replace (uses silueta.onnx matte)
    if state.bg_mode != "none":
        w, h = out_rgba.size
        matte = cached_matte
        if matte is None or matte.size != (w, h):
            try:
                matte = ImageEngine.compute_alpha_matte(out_rgba)
            except Exception:
                matte = None
        if state.bg_mode == "remove":
            if matte is not None:
                out_rgba.putalpha(matte)
        elif state.bg_mode in ("blur", "color", "image"):
            fg = out_rgba.copy()
            if matte is not None:
                fg.putalpha(matte)
            if state.bg_mode == "blur":
                bg = out_rgba.convert("RGB").filter(
                    ImageFilter.GaussianBlur(radius=max(2, int(state.bg_blur_radius)))
                ).convert("RGBA")
            elif state.bg_mode == "image" and state.bg_image_path and Path(state.bg_image_path).is_file():
                with Image.open(state.bg_image_path) as raw_bg:
                    bg = ImageOps.fit(ImageOps.exif_transpose(raw_bg).convert("RGBA"), (w, h), Image.Resampling.LANCZOS)
            else:
                rgb_bg = _hex_to_rgb255(state.bg_color)
                bg = Image.new("RGBA", (w, h), (rgb_bg[0], rgb_bg[1], rgb_bg[2], 255))
            bg.paste(fg, (0, 0), fg)
            out_rgba = bg

    # 5. Censor regions
    if state.censor_regions:
        w, h = out_rgba.size
        for reg in state.censor_regions:
            bn = reg.get("box_norm")
            if not bn or len(bn) != 4:
                continue
            x1 = max(0, min(int(round(bn[0] * w)), w - 1))
            y1 = max(0, min(int(round(bn[1] * h)), h - 1))
            x2 = max(x1 + 1, min(int(round(bn[2] * w)), w))
            y2 = max(y1 + 1, min(int(round(bn[3] * h)), h))
            patch = out_rgba.crop((x1, y1, x2, y2))
            cmode = str(reg.get("mode", "blur")).lower()
            strength = max(4, min(60, int(reg.get("strength", 20))))
            if cmode == "black":
                patch = Image.new("RGBA", patch.size, (0, 0, 0, 255))
            elif cmode == "pixelate":
                block = max(4, strength // 2)
                pw, ph = patch.size
                patch = patch.resize((max(1, pw // block), max(1, ph // block)), Image.Resampling.BILINEAR).resize(
                    (pw, ph), Image.Resampling.NEAREST
                )
            else:
                patch = patch.filter(ImageFilter.GaussianBlur(radius=strength))
            out_rgba.paste(patch, (x1, y1))

    # 6. Vector markup layer (pen / highlighter)
    if state.markup_strokes:
        w, h = out_rgba.size
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for st in state.markup_strokes:
            pts = st.get("points") or []
            if len(pts) < 2:
                continue
            r, g, b = _hex_to_rgb255(str(st.get("color", "#60a5e8")))
            is_hl = st.get("tool") == "highlighter"
            a_val = 110 if is_hl else 255
            width_px = max(2, int(round(float(st.get("width", 4)) * (w / 900.0))))
            if is_hl:
                width_px = max(width_px, int(w * 0.018))
            abs_pts = [(float(px) * w, float(py) * h) for px, py in pts]
            draw.line(abs_pts, fill=(r, g, b, a_val), width=width_px, joint="curve")
        out_rgba = Image.alpha_composite(out_rgba, overlay)

    # 7. Optional 2x upscale on export
    if for_export and state.upscale_2x:
        uw, uh = out_rgba.size
        has_a = state.bg_mode == "remove"
        a_up = out_rgba.getchannel("A").resize((uw * 2, uh * 2), Image.Resampling.LANCZOS) if has_a else None
        rgb_up = out_rgba.convert("RGB").resize((uw * 2, uh * 2), Image.Resampling.LANCZOS)
        y, cb, cr = rgb_up.convert("YCbCr").split()
        y = y.filter(ImageFilter.UnsharpMask(radius=1.0, percent=185, threshold=2))
        y = y.filter(ImageFilter.UnsharpMask(radius=2.2, percent=40, threshold=5))
        out_rgba = Image.merge("YCbCr", (y, cb, cr)).convert("RGBA")
        if a_up is not None:
            out_rgba.putalpha(a_up)

    return out_rgba


def export_photo_studio(
    input_path: Path,
    state: PhotoEditState,
    out_dir: Path,
    overwrite: bool = False,
) -> Path:
    ext = input_path.suffix.lower().lstrip(".")
    pil_fmt, safe_ext = FORMAT_MAP.get(ext, ("PNG", ".png"))
    if state.bg_mode == "remove":
        pil_fmt, safe_ext = "PNG", ".png"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = input_path if overwrite else (out_dir / f"{input_path.stem}_studio{safe_ext}")
    with Image.open(input_path) as raw:
        out_rgba = render_photo_studio(raw, state, for_export=True)
        if pil_fmt == "JPEG":
            out_rgb = out_rgba.convert("RGB")
            out_rgb.save(out_path, format="JPEG", quality=94, optimize=True)
        elif pil_fmt == "WEBP":
            out_rgba.save(out_path, format="WEBP", quality=93)
        else:
            out_rgba.save(out_path, format=pil_fmt)
    return out_path

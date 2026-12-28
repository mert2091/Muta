from __future__ import annotations

import io
from pathlib import Path
from PIL import Image, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:
    pass


FORMAT_MAP = {
    "jpg": ("JPEG", ".jpg"),
    "jpeg": ("JPEG", ".jpg"),
    "png": ("PNG", ".png"),
    "webp": ("WEBP", ".webp"),
    "avif": ("AVIF", ".avif"),
    "bmp": ("BMP", ".bmp"),
    "tiff": ("TIFF", ".tiff"),
    "tif": ("TIFF", ".tiff"),
    "ico": ("ICO", ".ico"),
    "pdf": ("PDF", ".pdf"),
}

_BG_SESSION = None
_BG_SESSION_PATH: str | None = None


class ImageEngine:
    @staticmethod
    def inspect_metadata(input_path: Path) -> dict[str, str]:
        info: dict[str, str] = {
            "Dosya": input_path.name,
            "Boyut": f"{input_path.stat().st_size / 1024:.1f} KB",
        }
        try:
            with Image.open(input_path) as img:
                info["Çözünürlük"] = f"{img.width} × {img.height}"
                info["Biçim / Mod"] = f"{img.format or '?'} ({img.mode})"
                exif = img.getexif()
                info["EXIF Etiketi"] = f"{len(exif)} alan" if exif else "Yok"
                extra_keys = [
                    k
                    for k in img.info.keys()
                    if k not in ("jfif", "jfif_version", "jfif_unit", "jfif_density")
                ]
                info["Ek Meta Alanlar"] = ", ".join(extra_keys[:6]) if extra_keys else "Yok"
        except Exception as exc:
            info["Not"] = str(exc)
        return info

    @staticmethod
    def convert(
        input_path: Path,
        target_format: str,
        out_dir: Path,
        quality: int = 88,
        keep_metadata: bool = True,
    ) -> Path:
        fmt_key = target_format.lower().lstrip(".")
        if fmt_key not in FORMAT_MAP:
            raise ValueError(f"Desteklenmeyen görsel hedef formatı: {target_format}")
        pil_fmt, ext = FORMAT_MAP[fmt_key]
        out_path = out_dir / f"{input_path.stem}{ext}"

        with Image.open(input_path) as raw:
            raw_exif = raw.info.get("exif") if keep_metadata else None
            img = ImageOps.exif_transpose(raw)
            if pil_fmt in ("JPEG", "PDF", "BMP") and img.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "P":
                    img = img.convert("RGBA")
                alpha = img.split()[-1] if img.mode in ("RGBA", "LA") else None
                bg.paste(img, mask=alpha)
                img = bg
            elif pil_fmt in ("JPEG", "PDF", "BMP") and img.mode != "RGB":
                img = img.convert("RGB")

            save_kwargs: dict = {}
            if pil_fmt == "JPEG":
                save_kwargs = {"quality": quality, "optimize": True}
                if raw_exif:
                    save_kwargs["exif"] = raw_exif
            elif pil_fmt == "WEBP":
                save_kwargs = {"quality": quality, "method": 4}
                if raw_exif:
                    save_kwargs["exif"] = raw_exif
            elif pil_fmt == "AVIF":
                save_kwargs = {"quality": quality}
            elif pil_fmt == "PNG":
                save_kwargs = {"optimize": True}
                if raw_exif:
                    save_kwargs["exif"] = raw_exif
            elif pil_fmt == "ICO":
                img.thumbnail((256, 256))

            img.save(out_path, format=pil_fmt, **save_kwargs)
        return out_path

    @staticmethod
    def compress(
        input_path: Path,
        out_dir: Path,
        quality: int = 72,
        target_kb: int | None = None,
        scale_percent: int = 100,
    ) -> Path:
        ext = input_path.suffix.lower().lstrip(".")
        with Image.open(input_path) as raw:
            img = ImageOps.exif_transpose(raw)
            if 10 <= scale_percent < 100:
                nw = max(1, int(img.width * scale_percent / 100))
                nh = max(1, int(img.height * scale_percent / 100))
                img = img.resize((nw, nh), Image.Resampling.LANCZOS)

            if target_kb and target_kb > 0:
                return ImageEngine._compress_to_target_kb(img, input_path, out_dir, target_kb)

            out_path = out_dir / f"{input_path.stem}_compressed{input_path.suffix.lower()}"
            if ext in ("jpg", "jpeg"):
                if img.mode != "RGB":
                    img = img.convert("RGB")
                img.save(out_path, format="JPEG", quality=quality, optimize=True, progressive=True)
            elif ext == "png":
                img.save(out_path, format="PNG", optimize=True, compress_level=9)
            elif ext == "webp":
                img.save(out_path, format="WEBP", quality=quality, method=6)
            else:
                out_path = out_dir / f"{input_path.stem}_compressed.jpg"
                if img.mode != "RGB":
                    img = img.convert("RGB")
                img.save(out_path, format="JPEG", quality=quality, optimize=True)
        return out_path

    @staticmethod
    def _compress_to_target_kb(img: Image.Image, input_path: Path, out_dir: Path, target_kb: int) -> Path:
        ext = input_path.suffix.lower().lstrip(".")
        pil_fmt = "WEBP" if ext == "webp" else "JPEG"
        out_ext = ".webp" if pil_fmt == "WEBP" else ".jpg"
        work = img.convert("RGB") if pil_fmt == "JPEG" and img.mode != "RGB" else img
        target_bytes = target_kb * 1024

        lo, hi = 12, 95
        best_bytes: bytes | None = None
        while lo <= hi:
            mid = (lo + hi) // 2
            buf = io.BytesIO()
            work.save(buf, format=pil_fmt, quality=mid, optimize=True)
            data = buf.getvalue()
            if len(data) <= target_bytes:
                best_bytes = data
                lo = mid + 1
            else:
                hi = mid - 1

        if best_bytes is None:
            buf = io.BytesIO()
            work.save(buf, format=pil_fmt, quality=12, optimize=True)
            best_bytes = buf.getvalue()

        out_path = out_dir / f"{input_path.stem}_{target_kb}kb{out_ext}"
        out_path.write_bytes(best_bytes)
        return out_path

    @staticmethod
    def remove_metadata(input_path: Path, out_dir: Path) -> Path:
        ext = input_path.suffix.lower().lstrip(".")
        pil_fmt, safe_ext = FORMAT_MAP.get(ext, ("PNG", ".png"))
        out_path = out_dir / f"{input_path.stem}_clean{safe_ext}"
        with Image.open(input_path) as raw:
            img = ImageOps.exif_transpose(raw)
            clean = Image.new(img.mode, img.size)
            pixel_data = img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata()
            clean.putdata(list(pixel_data))
            if pil_fmt == "JPEG" and clean.mode != "RGB":
                clean = clean.convert("RGB")
            clean.save(out_path, format=pil_fmt)
        return out_path

    @staticmethod
    def crop(input_path: Path, box: tuple[int, int, int, int], out_dir: Path) -> Path:
        return ImageEngine.crop_transform(input_path, box, out_dir)

    @staticmethod
    def crop_transform(
        input_path: Path,
        box: tuple[int, int, int, int] | None,
        out_dir: Path,
        rotate_deg: int = 0,
        flip_h: bool = False,
        overwrite: bool = False,
    ) -> Path:
        ext = input_path.suffix.lower().lstrip(".")
        pil_fmt, safe_ext = FORMAT_MAP.get(ext, ("PNG", ".png"))
        out_path = input_path if overwrite else (out_dir / f"{input_path.stem}_cropped{safe_ext}")
        with Image.open(input_path) as raw:
            img = ImageOps.exif_transpose(raw)
            rot = rotate_deg % 360
            if rot:
                img = img.rotate(-rot, expand=True)
            if flip_h:
                img = ImageOps.mirror(img)
            if box is not None:
                w, h = img.size
                x1 = max(0, min(int(box[0]), w - 1))
                y1 = max(0, min(int(box[1]), h - 1))
                x2 = max(x1 + 1, min(int(box[2]), w))
                y2 = max(y1 + 1, min(int(box[3]), h))
                img = img.crop((x1, y1, x2, y2))
            if pil_fmt == "JPEG" and img.mode != "RGB":
                img = img.convert("RGB")
            save_kwargs = {"quality": 93, "optimize": True} if pil_fmt in ("JPEG", "WEBP") else {}
            img.save(out_path, format=pil_fmt, **save_kwargs)
        return out_path

    @staticmethod
    def censor(input_path: Path, regions: list[dict], out_dir: Path) -> Path:
        from PIL import ImageFilter

        ext = input_path.suffix.lower().lstrip(".")
        pil_fmt, safe_ext = FORMAT_MAP.get(ext, ("PNG", ".png"))
        out_path = out_dir / f"{input_path.stem}_censored{safe_ext}"
        with Image.open(input_path) as raw:
            img = ImageOps.exif_transpose(raw).convert("RGBA")
            w, h = img.size
            for reg in regions:
                box = reg.get("box")
                if not box or len(box) != 4:
                    continue
                x1 = max(0, min(int(box[0]), w - 1))
                y1 = max(0, min(int(box[1]), h - 1))
                x2 = max(x1 + 1, min(int(box[2]), w))
                y2 = max(y1 + 1, min(int(box[3]), h))
                mode = str(reg.get("mode", "blur")).lower()
                strength = max(4, min(60, int(reg.get("strength", 20))))
                patch = img.crop((x1, y1, x2, y2))
                if mode == "black":
                    patch = Image.new("RGBA", patch.size, (0, 0, 0, 255))
                elif mode == "pixelate":
                    block = max(4, strength // 2)
                    pw, ph = patch.size
                    sw = max(1, pw // block)
                    sh = max(1, ph // block)
                    patch = patch.resize((sw, sh), Image.Resampling.BILINEAR).resize(
                        (pw, ph), Image.Resampling.NEAREST
                    )
                else:
                    patch = patch.filter(ImageFilter.GaussianBlur(radius=strength))
                img.paste(patch, (x1, y1))
            if pil_fmt == "JPEG":
                img = img.convert("RGB")
                img.save(out_path, format=pil_fmt, quality=92, optimize=True)
            else:
                img.save(out_path, format=pil_fmt)
        return out_path

    @staticmethod
    def apply_adjust_pil(
        img: Image.Image,
        brightness: float = 1.0,
        contrast: float = 1.0,
        saturation: float = 1.0,
        sharpness: float = 1.0,
        warmth: float = 0.0,
        preset: str = "original",
    ) -> Image.Image:
        import numpy as np
        from PIL import ImageEnhance

        has_alpha = img.mode in ("RGBA", "LA")
        alpha = img.getchannel("A") if has_alpha else None
        work = img.convert("RGB")

        p = (preset or "original").lower()
        if p == "vivid":
            saturation *= 1.32
            contrast *= 1.12
        elif p == "bw":
            saturation = 0.0
            contrast *= 1.14
        elif p == "sepia":
            arr = np.asarray(work, dtype=np.float32)
            r = arr[..., 0] * 0.393 + arr[..., 1] * 0.769 + arr[..., 2] * 0.189
            g = arr[..., 0] * 0.349 + arr[..., 1] * 0.686 + arr[..., 2] * 0.168
            b = arr[..., 0] * 0.272 + arr[..., 1] * 0.534 + arr[..., 2] * 0.131
            work = Image.fromarray(np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8))
        elif p == "cool":
            warmth -= 20.0
            contrast *= 1.06
        elif p == "cinematic":
            contrast *= 1.18
            saturation *= 0.88
            warmth += 10.0

        if abs(brightness - 1.0) > 1e-3:
            work = ImageEnhance.Brightness(work).enhance(max(0.2, min(2.2, brightness)))
        if abs(contrast - 1.0) > 1e-3:
            work = ImageEnhance.Contrast(work).enhance(max(0.2, min(2.2, contrast)))
        if abs(saturation - 1.0) > 1e-3:
            work = ImageEnhance.Color(work).enhance(max(0.0, min(2.5, saturation)))
        if abs(sharpness - 1.0) > 1e-3:
            work = ImageEnhance.Sharpness(work).enhance(max(0.0, min(3.0, sharpness)))
        if abs(warmth) > 0.5:
            arr = np.asarray(work, dtype=np.float32)
            w_shift = max(-60.0, min(60.0, warmth)) * 0.65
            arr[..., 0] = np.clip(arr[..., 0] + w_shift, 0, 255)
            arr[..., 2] = np.clip(arr[..., 2] - w_shift, 0, 255)
            work = Image.fromarray(arr.astype(np.uint8))

        if alpha is not None:
            work = work.convert("RGBA")
            work.putalpha(alpha)
        return work

    @staticmethod
    def adjust(
        input_path: Path,
        out_dir: Path,
        brightness: float = 1.0,
        contrast: float = 1.0,
        saturation: float = 1.0,
        sharpness: float = 1.0,
        warmth: float = 0.0,
        preset: str = "original",
    ) -> Path:
        ext = input_path.suffix.lower().lstrip(".")
        pil_fmt, safe_ext = FORMAT_MAP.get(ext, ("PNG", ".png"))
        out_path = out_dir / f"{input_path.stem}_edited{safe_ext}"
        with Image.open(input_path) as raw:
            img = ImageOps.exif_transpose(raw)
            out_im = ImageEngine.apply_adjust_pil(
                img,
                brightness=brightness,
                contrast=contrast,
                saturation=saturation,
                sharpness=sharpness,
                warmth=warmth,
                preset=preset,
            )
            if pil_fmt == "JPEG" and out_im.mode != "RGB":
                out_im = out_im.convert("RGB")
            save_kwargs = {"quality": 93, "optimize": True} if pil_fmt in ("JPEG", "WEBP") else {}
            out_im.save(out_path, format=pil_fmt, **save_kwargs)
        return out_path

    @staticmethod
    def _parse_hex_color(hex_color: str) -> tuple[int, int, int]:
        c = (hex_color or "#111827").strip().lstrip("#")
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        if len(c) != 6:
            return (17, 24, 39)
        try:
            return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
        except ValueError:
            return (17, 24, 39)

    @staticmethod
    def add_background_pil(
        img: Image.Image,
        mode: str = "color",
        color: str = "#111827",
        blur_radius: int = 18,
        bg_image_path: str | Path | None = None,
        remove_bg_first: bool = False,
        padding_pct: int = 0,
        radius_px: int = 0,
        matte: Image.Image | None = None,
    ) -> Image.Image:
        from PIL import ImageDraw, ImageFilter

        orig = ImageOps.exif_transpose(img).convert("RGBA")
        w, h = orig.size

        fg = orig.copy()
        if remove_bg_first:
            alpha = matte if matte is not None else ImageEngine.compute_alpha_matte(orig)
            if alpha is not None:
                fg.putalpha(alpha.resize((w, h), Image.Resampling.LANCZOS))

        pad_x = int(w * max(0, min(35, padding_pct)) / 100.0)
        pad_y = int(h * max(0, min(35, padding_pct)) / 100.0)
        cw = w + pad_x * 2
        ch = h + pad_y * 2

        m = (mode or "color").lower()
        if m == "blur":
            bg = orig.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
            bg = bg.filter(ImageFilter.GaussianBlur(radius=max(2, min(60, int(blur_radius))))).convert("RGBA")
        elif m == "image" and bg_image_path and Path(bg_image_path).is_file():
            with Image.open(bg_image_path) as raw_bg:
                bg = ImageOps.fit(ImageOps.exif_transpose(raw_bg).convert("RGBA"), (cw, ch), Image.Resampling.LANCZOS)
        else:
            rgb = ImageEngine._parse_hex_color(color)
            bg = Image.new("RGBA", (cw, ch), (rgb[0], rgb[1], rgb[2], 255))

        if radius_px > 0:
            rmask = Image.new("L", (w, h), 0)
            draw = ImageDraw.Draw(rmask)
            draw.rounded_rectangle((0, 0, w - 1, h - 1), radius=min(radius_px, min(w, h) // 2), fill=255)
            existing_a = fg.getchannel("A")
            import numpy as np

            comb = (np.asarray(existing_a, dtype=np.uint16) * np.asarray(rmask, dtype=np.uint16)) // 255
            fg.putalpha(Image.fromarray(comb.astype(np.uint8), mode="L"))

        bg.paste(fg, (pad_x, pad_y), fg)
        return bg

    @staticmethod
    def add_background(
        input_path: Path,
        out_dir: Path,
        mode: str = "color",
        color: str = "#111827",
        blur_radius: int = 18,
        bg_image_path: str | Path | None = None,
        remove_bg_first: bool = False,
        padding_pct: int = 0,
        radius_px: int = 0,
    ) -> Path:
        out_path = out_dir / f"{input_path.stem}_bg.png"
        with Image.open(input_path) as raw:
            out_im = ImageEngine.add_background_pil(
                raw,
                mode=mode,
                color=color,
                blur_radius=blur_radius,
                bg_image_path=bg_image_path,
                remove_bg_first=remove_bg_first,
                padding_pct=padding_pct,
                radius_px=radius_px,
            )
            out_im.save(out_path, format="PNG")
        return out_path

    @staticmethod
    def create_pdf(input_paths: list[Path], out_dir: Path) -> Path:
        if not input_paths:
            raise ValueError("PDF oluşturmak için en az bir görsel seçin.")
        pages: list[Image.Image] = []
        for p in input_paths:
            with Image.open(p) as raw:
                img = ImageOps.exif_transpose(raw)
                if img.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    if img.mode == "P":
                        img = img.convert("RGBA")
                    bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
                    pages.append(bg)
                else:
                    pages.append(img.convert("RGB"))
        name = f"{input_paths[0].stem}.pdf" if len(input_paths) == 1 else f"{input_paths[0].stem}_combined.pdf"
        out_path = out_dir / name
        pages[0].save(out_path, format="PDF", save_all=True, append_images=pages[1:])
        return out_path

    @staticmethod
    def upscale_2x(input_path: Path, out_dir: Path) -> Path:
        from PIL import ImageEnhance, ImageFilter

        ext = input_path.suffix.lower().lstrip(".")
        pil_fmt, safe_ext = FORMAT_MAP.get(ext, ("PNG", ".png"))
        out_path = out_dir / f"{input_path.stem}_2x{safe_ext}"
        with Image.open(input_path) as raw:
            img = ImageOps.exif_transpose(raw)
            w, h = img.size
            alpha_up = None
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                alpha_up = rgba.getchannel("A").resize((w * 2, h * 2), Image.Resampling.LANCZOS)
                rgb = rgba.convert("RGB")
            else:
                rgb = img.convert("RGB")

            rgb_up = rgb.resize((w * 2, h * 2), Image.Resampling.LANCZOS)
            y, cb, cr = rgb_up.convert("YCbCr").split()
            y = y.filter(ImageFilter.UnsharpMask(radius=1.0, percent=190, threshold=2))
            y = y.filter(ImageFilter.UnsharpMask(radius=2.4, percent=45, threshold=5))
            y = ImageEnhance.Contrast(y).enhance(1.05)
            enhanced = Image.merge("YCbCr", (y, cb, cr)).convert("RGB")

            if alpha_up is not None and pil_fmt != "JPEG":
                enhanced = enhanced.convert("RGBA")
                enhanced.putalpha(alpha_up)

            save_kwargs: dict = {}
            if pil_fmt in ("JPEG", "WEBP", "AVIF"):
                save_kwargs["quality"] = 94
            if pil_fmt == "JPEG":
                save_kwargs["optimize"] = True
            enhanced.save(out_path, format=pil_fmt, **save_kwargs)
        return out_path

    @staticmethod
    def _ensure_bg_model() -> Path | None:
        import urllib.request

        from muta.core.settings import app_data_dir

        models_dir = app_data_dir() / "models"
        candidates = [
            (
                "silueta.onnx",
                "https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx",
                10_000_000,
                40,
            ),
            (
                "u2netp.onnx",
                "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx",
                1_000_000,
                25,
            ),
        ]
        for fname, url, min_size, timeout in candidates:
            model_path = models_dir / fname
            if model_path.is_file() and model_path.stat().st_size > min_size:
                return model_path
            tmp_path = model_path.with_suffix(".onnx.part")
            try:
                models_dir.mkdir(parents=True, exist_ok=True)
                req = urllib.request.Request(url, headers={"User-Agent": "Muta/2.7"})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    with tmp_path.open("wb") as out_f:
                        while True:
                            chunk = resp.read(65536)
                            if not chunk:
                                break
                            out_f.write(chunk)
                if tmp_path.stat().st_size > min_size:
                    tmp_path.replace(model_path)
                    return model_path
                tmp_path.unlink(missing_ok=True)
            except Exception:
                try:
                    tmp_path.unlink(missing_ok=True)
                except Exception:
                    pass
        return None

    @staticmethod
    def compute_alpha_matte(img: Image.Image) -> Image.Image | None:
        import numpy as np
        import onnxruntime as ort

        model_path = ImageEngine._ensure_bg_model()
        if model_path is None:
            return None
        global _BG_SESSION, _BG_SESSION_PATH
        if _BG_SESSION is None or _BG_SESSION_PATH != str(model_path):
            _BG_SESSION = ort.InferenceSession(
                str(model_path), providers=["CPUExecutionProvider"]
            )
            _BG_SESSION_PATH = str(model_path)

        orig = ImageOps.exif_transpose(img).convert("RGB")
        w, h = orig.size
        resized = orig.resize((320, 320), Image.Resampling.BILINEAR)
        arr = np.asarray(resized, dtype=np.float32) / 255.0
        arr = (arr - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array(
            [0.229, 0.224, 0.225], dtype=np.float32
        )
        inp = np.transpose(arr, (2, 0, 1))[None, ...]

        input_name = _BG_SESSION.get_inputs()[0].name
        outputs = _BG_SESSION.run(None, {input_name: inp})
        pred = np.squeeze(outputs[0]).astype(np.float32)
        p_min, p_max = float(pred.min()), float(pred.max())
        if p_max - p_min > 1e-6:
            matte = (pred - p_min) / (p_max - p_min)
        else:
            matte = np.zeros_like(pred)
        matte = np.clip((matte - 0.08) / 0.84, 0.0, 1.0)
        return Image.fromarray((matte * 255.0).astype(np.uint8), mode="L").resize(
            (w, h), Image.Resampling.LANCZOS
        )

    @staticmethod
    def _remove_bg_onnx(input_path: Path, _model_path: Path | None, out_path: Path) -> bool:
        with Image.open(input_path) as raw:
            orig = ImageOps.exif_transpose(raw).convert("RGBA")
            mask_img = ImageEngine.compute_alpha_matte(orig)
            if mask_img is None:
                return False
            orig.putalpha(mask_img)
            orig.save(out_path, format="PNG")
        return True

    @staticmethod
    def remove_background(input_path: Path, out_dir: Path) -> Path:
        out_path = out_dir / f"{input_path.stem}_nobg.png"
        try:
            import rembg  # type: ignore

            data = input_path.read_bytes()
            result = rembg.remove(data)
            out_path.write_bytes(result)
            return out_path
        except Exception:
            pass

        try:
            if ImageEngine._remove_bg_onnx(input_path, None, out_path):
                return out_path
        except Exception:
            pass

        # Offline fallback: border-connected flood-fill from image corners
        from collections import deque

        with Image.open(input_path) as raw:
            img = ImageOps.exif_transpose(raw).convert("RGBA")
            w, h = img.size
            px = img.load()
            corners = [
                px[0, 0][:3],
                px[max(0, w - 1), 0][:3],
                px[0, max(0, h - 1)][:3],
                px[max(0, w - 1), max(0, h - 1)][:3],
            ]
            bg_r = sorted(c[0] for c in corners)[1]
            bg_g = sorted(c[1] for c in corners)[1]
            bg_b = sorted(c[2] for c in corners)[1]
            tol = 38.0
            feather = 22.0
            visited = [[False] * w for _ in range(h)]
            q: deque[tuple[int, int]] = deque()
            for x in range(w):
                for y in (0, h - 1):
                    if not visited[y][x]:
                        visited[y][x] = True
                        q.append((x, y))
            for y in range(h):
                for x in (0, w - 1):
                    if not visited[y][x]:
                        visited[y][x] = True
                        q.append((x, y))

            while q:
                cx, cy = q.popleft()
                r, g, b, a = px[cx, cy]
                dist = ((r - bg_r) ** 2 + (g - bg_g) ** 2 + (b - bg_b) ** 2) ** 0.5
                if dist <= tol:
                    px[cx, cy] = (r, g, b, 0)
                    for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                        if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                            visited[ny][nx] = True
                            q.append((nx, ny))
                elif dist < tol + feather:
                    alpha = int(a * ((dist - tol) / feather))
                    px[cx, cy] = (r, g, b, alpha)
            img.save(out_path, format="PNG")
        return out_path

    @staticmethod
    def ocr_image(input_path: Path, out_dir: Path) -> Path:
        import subprocess
        import sys

        out_path = out_dir / f"{input_path.stem}_ocr.txt"
        if sys.platform != "win32":
            out_path.write_text("", encoding="utf-8")
            return out_path
        ps_path = str(input_path.resolve()).replace("'", "''")
        ps_script = f"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
function Await($WinRtTask, $ResultType) {{
  $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
  $netTask = $asTask.Invoke($null, @($WinRtTask))
  $netTask.Wait(-1) | Out-Null
  $netTask.Result
}}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{ps_path}')) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Write-Output $result.Text
"""
        kw: dict = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": 30}
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], **kw)
        text = (proc.stdout or "").strip()
        if proc.returncode != 0 and not text:
            raise RuntimeError("Görselden metin okunamadı (Windows OCR hatası).")
        out_path.write_text(text or "Görselde metin bulunamadı.", encoding="utf-8")
        return out_path

from __future__ import annotations

from pathlib import Path
from PIL import Image


class QREngine:
    @staticmethod
    def read_codes(input_path: Path) -> list[str]:
        import zxingcpp

        with Image.open(input_path) as img:
            results = zxingcpp.read_barcodes(img)
        return [r.text for r in results if r.text]

    @staticmethod
    def export_text(input_paths: list[Path], out_dir: Path) -> tuple[Path, list[str]]:
        lines: list[str] = []
        all_codes: list[str] = []
        for p in input_paths:
            codes = QREngine.read_codes(p)
            all_codes.extend(codes)
            if codes:
                for c in codes:
                    lines.append(f"{p.name}: {c}")
            else:
                lines.append(f"{p.name}: (QR / barkod bulunamadı)")
        out_path = out_dir / f"{input_paths[0].stem}_qr.txt"
        out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return out_path, all_codes

    @staticmethod
    def create_qr(text: str, out_dir: Path, filename: str = "qr_code.png", box_size: int = 10) -> Path:
        import qrcode

        payload = (text or "").strip()
        if not payload:
            raise ValueError("QR kod içeriği boş olamaz.")
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=max(4, min(20, int(box_size))),
            border=3,
        )
        qr.add_data(payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / filename
        img.save(out_path, format="PNG")
        return out_path

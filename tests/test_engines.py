from pathlib import Path
import subprocess
import sys
import zipfile
import pytest
from PIL import Image
import zxingcpp

from muta.core.toolchain import Toolchain
from muta.engines.archive_engine import ArchiveEngine
from muta.engines.router import ConversionRouter


def _make_sample_png(path: Path, color=(244, 196, 48)) -> Path:
    img = Image.new("RGBA", (120, 90), (*color, 255))
    img.save(path, format="PNG")
    return path


def test_image_convert_compress_crop_meta_and_pdf_roundtrip(tmp_path: Path):
    router = ConversionRouter()
    png1 = _make_sample_png(tmp_path / "one.png", (240, 190, 40))
    png2 = _make_sample_png(tmp_path / "two.png", (40, 120, 220))
    out_dir = tmp_path / "out"

    # Convert PNG -> JPG & WEBP
    res_jpg = router.convert([png1], "jpg", output_dir=out_dir)
    assert res_jpg.outputs[0].suffix == ".jpg" and res_jpg.outputs[0].exists()

    res_webp = router.convert([png1], "webp", output_dir=out_dir)
    assert res_webp.outputs[0].suffix == ".webp" and res_webp.outputs[0].exists()

    # Crop
    res_crop = router.run_tool("cropImage", [png1], output_dir=out_dir, options={"box": (10, 10, 70, 50)})
    with Image.open(res_crop.outputs[0]) as cropped:
        assert cropped.size == (60, 40)

    # Remove metadata
    res_clean = router.run_tool("removeMetadata", [png1], output_dir=out_dir)
    assert res_clean.outputs[0].exists()

    # Images -> PDF -> Split -> Merge -> Render to PNG -> Compress
    res_pdf = router.run_tool("createPDF", [png1, png2], output_dir=out_dir)
    pdf_path = res_pdf.outputs[0]
    assert pdf_path.suffix == ".pdf"

    res_split = router.run_tool("splitPDF", [pdf_path], output_dir=out_dir)
    assert len(res_split.outputs) == 1
    assert res_split.outputs[0].is_dir()
    split_files = sorted(res_split.outputs[0].glob("*.pdf"))
    assert len(split_files) == 2

    res_merge = router.run_tool("mergePDF", split_files, output_dir=out_dir)
    assert res_merge.outputs[0].exists()

    res_render = router.convert([pdf_path], "png", output_dir=out_dir)
    assert len(res_render.outputs) == 1
    assert res_render.outputs[0].is_dir()
    assert len(list(res_render.outputs[0].glob("*.png"))) == 2

    res_comp_pdf = router.run_tool("compress", [pdf_path], output_dir=out_dir)
    assert res_comp_pdf.outputs[0].exists()


def test_archive_zip_and_zip_slip_guard(tmp_path: Path):
    router = ConversionRouter()
    f1 = tmp_path / "hello.txt"
    f1.write_text("merhaba muta", encoding="utf-8")
    out_dir = tmp_path / "out"

    res_zip = router.run_tool("createArchive", [f1], output_dir=out_dir)
    zip_path = res_zip.outputs[0]
    assert zip_path.suffix == ".zip"

    res_ext = router.run_tool("extractArchive", [zip_path], output_dir=out_dir)
    extracted_file = res_ext.outputs[0] / "hello.txt"
    assert extracted_file.read_text(encoding="utf-8") == "merhaba muta"

    # Malicious Zip-Slip archive must be rejected
    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escaped.txt", "nope")
    with pytest.raises(ValueError, match="Güvensiz arşiv yolu"):
        ArchiveEngine.extract(evil_zip, out_dir)


def test_qr_code_roundtrip(tmp_path: Path):
    qr_path = tmp_path / "qr.png"
    barcode = zxingcpp.create_barcode("https://muta.local/test", zxingcpp.BarcodeFormat.QRCode)
    img = Image.fromarray(zxingcpp.write_barcode_to_image(barcode, scale=6))
    img.save(qr_path)

    router = ConversionRouter()
    res = router.run_tool("readQRCode", [qr_path], output_dir=tmp_path / "out")
    assert "https://muta.local/test" in res.extra_text
    assert res.outputs[0].exists()


def test_media_engine_real_ffmpeg(tmp_path: Path):
    tc = Toolchain()
    ffmpeg = tc.require("ffmpeg")
    sample_mp4 = tmp_path / "sample.mp4"
    creation = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    subprocess.check_call(
        [
            str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=gold:s=160x120:d=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(sample_mp4),
        ],
        creationflags=creation,
    )

    router = ConversionRouter(tc)
    out_dir = tmp_path / "out"

    dur = router.media.probe_duration(sample_mp4)
    assert 1.5 <= dur <= 2.5

    # Convert MP4 -> MP3 and GIF
    res_mp3 = router.convert([sample_mp4], "mp3", output_dir=out_dir)
    assert res_mp3.outputs[0].suffix == ".mp3" and res_mp3.outputs[0].stat().st_size > 0

    res_gif = router.convert([sample_mp4], "gif", output_dir=out_dir)
    assert res_gif.outputs[0].suffix == ".gif" and res_gif.outputs[0].stat().st_size > 0

    # Mute and trim
    res_mute = router.run_tool("muteVideo", [sample_mp4], output_dir=out_dir)
    assert res_mute.outputs[0].exists()

    res_trim = router.run_tool("trimVideo", [sample_mp4], output_dir=out_dir, options={"start": 0.2, "end": 1.2})
    assert res_trim.outputs[0].exists()


def test_expanded_doc_archive_audio_and_sound_volume(tmp_path: Path):
    from muta.core.catalog import FeatureCatalog
    from muta.core.settings import AppSettings
    from muta.ui.wheel_overlay import _build_tick_wav

    cat = FeatureCatalog.load()
    assert len(cat.conversion_matrix) >= 30

    router = ConversionRouter()
    out_dir = tmp_path / "expanded_out"

    # TXT -> PDF -> TXT roundtrip
    sample_txt = tmp_path / "notlar.txt"
    sample_txt.write_text("Merhaba Muta!\nİkinci satır.", encoding="utf-8")
    res_pdf = router.convert([sample_txt], "pdf", output_dir=out_dir)
    assert res_pdf.outputs[0].suffix == ".pdf" and res_pdf.outputs[0].stat().st_size > 0

    res_txt = router.convert([res_pdf.outputs[0]], "txt", output_dir=out_dir)
    assert "Merhaba Muta" in res_txt.outputs[0].read_text(encoding="utf-8")

    # ZIP -> 7Z -> TAR cross-conversion
    src_file = tmp_path / "a.txt"
    src_file.write_text("ic", encoding="utf-8")
    zip_out = ArchiveEngine.create_zip([src_file], tmp_path)
    res_7z = router.convert([zip_out], "7z", output_dir=out_dir)
    assert res_7z.outputs[0].suffix == ".7z" and res_7z.outputs[0].stat().st_size > 0

    res_tar = router.convert([res_7z.outputs[0]], "tar", output_dir=out_dir)
    assert res_tar.outputs[0].suffix == ".tar" and res_tar.outputs[0].stat().st_size > 0

    # Audio OPUS/AAC conversion via real ffmpeg
    ffmpeg = router.toolchain.require("ffmpeg")
    sample_wav = tmp_path / "tone.wav"
    creation = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    subprocess.check_call(
        [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", str(sample_wav)],
        creationflags=creation,
    )
    res_opus = router.convert([sample_wav], "opus", output_dir=out_dir)
    assert res_opus.outputs[0].suffix == ".opus" and res_opus.outputs[0].stat().st_size > 0

    # Sound volume setting & tick WAV generation
    s = AppSettings()
    assert 0 <= s.sound_volume <= 100
    assert len(_build_tick_wav(70)) > 44
    assert _build_tick_wav(0) == b""

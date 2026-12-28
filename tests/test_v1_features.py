from pathlib import Path
from PIL import Image

from muta.engines.image_engine import ImageEngine
from muta.engines.pdf_engine import PDFEngine, parse_page_ranges
from muta.engines.router import ConversionRouter


def test_image_target_kb_compression_and_metadata_inspect(tmp_path: Path):
    src = tmp_path / "noisy.png"
    img = Image.effect_noise((600, 400), 60).convert("RGB")
    img.save(src, format="PNG")

    meta = ImageEngine.inspect_metadata(src)
    assert meta["Çözünürlük"] == "600 × 400"

    router = ConversionRouter()
    res = router.run_tool(
        "compress",
        [src],
        output_dir=tmp_path / "out",
        options={"target_kb": 40, "scale_percent": 80},
    )
    out = res.outputs[0]
    assert out.exists()
    assert out.stat().st_size <= 45 * 1024


def test_pdf_split_ranges_and_organize_reorder_rotate(tmp_path: Path):
    pages = []
    for i, col in enumerate([(220, 60, 60), (60, 180, 60), (60, 90, 220)]):
        p = tmp_path / f"p{i}.png"
        Image.new("RGB", (200, 280), col).save(p)
        pages.append(p)

    router = ConversionRouter()
    pdf = router.run_tool("createPDF", pages, output_dir=tmp_path).outputs[0]
    assert PDFEngine.page_count(pdf) == 3

    # Range split: "1-2, 3"
    groups = parse_page_ranges("1-2, 3", 3)
    assert groups == [[0, 1], [2]]
    split_res = router.run_tool(
        "splitPDF", [pdf], output_dir=tmp_path / "split", options={"ranges_spec": "1-2, 3"}
    )
    assert len(split_res.outputs) == 1
    assert split_res.outputs[0].is_dir()
    split_files = {p.name: p for p in split_res.outputs[0].glob("*.pdf")}
    assert len(split_files) == 2
    assert PDFEngine.page_count(next(p for n, p in split_files.items() if "part_001" in n)) == 2
    assert PDFEngine.page_count(next(p for n, p in split_files.items() if "page_003" in n)) == 1

    # Organize: reverse order, duplicate first, rotate 90
    org_res = router.run_tool(
        "organizePDF",
        [pdf],
        output_dir=tmp_path / "org",
        options={"page_specs": [(2, 90), (0, 0), (0, 0)]},
    )
    assert PDFEngine.page_count(org_res.outputs[0]) == 3

    thumbs = PDFEngine.render_thumbnails(org_res.outputs[0])
    assert len(thumbs) == 3

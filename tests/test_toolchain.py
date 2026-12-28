from muta.core.catalog import FeatureCatalog
from muta.core.toolchain import Toolchain


def test_toolchain_detects_installed_tools():
    tc = Toolchain()
    status = tc.status()
    assert status["ffmpeg"].available, "Sistemdeki FFmpeg algılanamadı"
    assert status["ffprobe"].available, "Sistemdeki FFprobe algılanamadı"
    assert status["yt-dlp"].available, "yt-dlp (.venv veya yerel) algılanamadı"


def test_catalog_loads_and_intersects_formats():
    cat = FeatureCatalog.load()
    assert len(cat.conversion_matrix) >= 20
    targets = cat.conversion_targets(["a.png", "b.jpg"])
    assert "webp" in targets
    assert "pdf" in targets
    tools = dict(cat.available_tools(["a.pdf", "b.pdf"]))
    assert "mergePDF" in tools

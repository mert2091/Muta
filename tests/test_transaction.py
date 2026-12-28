from pathlib import Path
import pytest

from muta.core.transaction import ExportTransaction


def test_transaction_publishes_and_avoids_collisions(tmp_path: Path):
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "sample.txt").write_text("existing", encoding="utf-8")

    with ExportTransaction() as tx:
        stage = tx.make_staging_dir("s")
        f = stage / "sample.txt"
        f.write_text("new-content", encoding="utf-8")
        tx.record(f, dest)
        published = tx.publish()

    assert len(published) == 1
    assert published[0].name == "sample (2).txt"
    assert published[0].read_text(encoding="utf-8") == "new-content"
    assert (dest / "sample.txt").read_text(encoding="utf-8") == "existing"


def test_transaction_leaves_destination_clean_on_error(tmp_path: Path):
    dest = tmp_path / "out"
    dest.mkdir()

    with pytest.raises(RuntimeError):
        with ExportTransaction() as tx:
            stage = tx.make_staging_dir("s")
            f = stage / "partial.txt"
            f.write_text("half", encoding="utf-8")
            tx.record(f, dest)
            raise RuntimeError("boom before publish")

    assert list(dest.iterdir()) == []

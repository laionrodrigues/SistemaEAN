import json

from gtin_capture.main import selftest
from tests.helpers import scene


def test_selftest_reads_image_through_worker(tmp_path):
    img = tmp_path / "foto.png"
    scene().save(img)
    out = tmp_path / "res.json"
    assert selftest(img, out) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["status"] == "ok"
    assert data["codes"] == ["7891000315507"]


def test_selftest_missing_file(tmp_path):
    out = tmp_path / "res.json"
    assert selftest(tmp_path / "nao_existe.png", out) == 2
    assert json.loads(out.read_text(encoding="utf-8"))["status"] == "error"

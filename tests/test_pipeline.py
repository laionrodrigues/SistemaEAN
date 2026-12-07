import io

import pytest
from PIL import Image

from gtin_capture.engine import pipeline
from gtin_capture.engine.gtin import normalize14
from tests.helpers import scene

NEVER = lambda: False  # noqa: E731
DECOY = "7896004000015"


def codes(result):
    return [r.code for r in result.reads]


def test_scan_clean_high():
    res = pipeline.scan(scene(), "full", NEVER)
    assert res.status == "ok"
    assert codes(res) == ["7891000315507"]
    assert res.reads[0].confidence == "high"
    assert Image.open(io.BytesIO(res.reads[0].crop_png)).size[0] > 50


def test_scan_rotated_blurry():
    res = pipeline.scan(scene(angle=63, blur=1.6), "full", NEVER)
    assert res.status == "ok" and codes(res) == ["7891000315507"]


def test_decoy_never_high():
    res = pipeline.scan(scene(blur=7.0, decoy=DECOY), "full", NEVER)
    assert DECOY not in codes(res)
    assert all(r.confidence == "medium" for r in res.reads)


def test_decoy_does_not_beat_barcode():
    res = pipeline.scan(scene(decoy=DECOY), "full", NEVER)
    assert res.status == "ok" and codes(res) == ["7891000315507"]


def test_upside_down():
    res = pipeline.scan(scene(upside_down=True), "full", NEVER)
    assert res.status == "ok" and codes(res) == ["7891000315507"]


def test_two_codes_ambiguous():
    img = scene()
    other = scene(code="96385074", fmt="EAN8", width=300)
    img.paste(other.crop((480, 380, 820, 560)), (1150, 850))
    res = pipeline.scan(img, "full", NEVER)
    assert res.status == "ambiguous"
    assert {normalize14(c) for c in codes(res)} == {normalize14("7891000315507"), normalize14("96385074")}


def test_blank_not_found(monkeypatch):
    calls = []
    monkeypatch.setattr(pipeline, "ocr_band", lambda *a, **k: calls.append(1))
    res = pipeline.scan(Image.new("RGB", (1200, 900), (210, 200, 190)), "full", NEVER)
    assert res.status == "not_found"
    assert calls == []


def test_region_mode_reads_selection():
    crop = scene().crop((470, 370, 1050, 620))
    res = pipeline.scan(crop, "region", NEVER)
    assert res.status == "ok" and codes(res) == ["7891000315507"]


def test_cancelled():
    res = pipeline.scan(scene(), "full", lambda: True)
    assert res.status == "cancelled" and res.reads == []


@pytest.mark.slow
def test_benchmark_gate(tmp_path):
    from tools.benchmark import run
    from tools.make_synthetic import make_dataset

    make_dataset(tmp_path, n=100, seed=99)
    report = run(tmp_path, lambda img: pipeline.scan(img, "full", NEVER))
    assert report["total"]["wrong_high"] == 0, report["total"]

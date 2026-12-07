"""Regressões encontradas no benchmark sintético (seed 1234)."""
import csv

import pytest
from PIL import Image

from gtin_capture.engine import pipeline
from gtin_capture.engine.gtin import normalize14
from tools.make_synthetic import make_dataset

NEVER = lambda: False  # noqa: E731


@pytest.fixture(scope="module")
def first30(tmp_path_factory):
    d = tmp_path_factory.mktemp("syn")
    make_dataset(d, n=30, seed=1234)
    rows = {r["file"]: r for r in csv.DictReader(open(d / "labels.csv", encoding="utf-8"))}
    return d, rows


def _scan(first30, name):
    d, rows = first30
    res = pipeline.scan(Image.open(d / name).convert("RGB"), "full", NEVER)
    return res, rows[name]["gtin"]


def test_upce_false_positive_not_accepted(first30):
    # imagem 0009: zxing achava um UPC-E falso numa faixa do EAN-13 e ele era aceito com confiança alta
    res, expected = _scan(first30, "0009.jpg")
    for r in res.reads:
        if r.confidence == "high":
            assert normalize14(r.code) == normalize14(expected)


@pytest.mark.ocr
@pytest.mark.parametrize("name", ["0016.jpg", "0029.jpg"])
def test_blurry_digits_read_by_ocr(first30, name):
    res, expected = _scan(first30, name)
    assert res.status == "ok"
    assert normalize14(res.reads[0].code) == normalize14(expected)
    assert res.reads[0].confidence == "medium"


@pytest.mark.parametrize("name", ["0017.jpg", "0028.jpg"])
def test_opencv_detection_kept_on_blur(first30, name):
    # o detector do OpenCV achava o código, mas a nota de nitidez o descartava
    import numpy as np

    from gtin_capture.engine.detect import find_candidates
    from gtin_capture.engine.preprocess import prepare

    d, _ = first30
    assert find_candidates(prepare(Image.open(d / name)), NEVER)


@pytest.mark.ocr
@pytest.mark.parametrize("name", ["0017.jpg", "0028.jpg"])
def test_hard_images_read(first30, name):
    res, expected = _scan(first30, name)
    assert res.status == "ok" and normalize14(res.reads[0].code) == normalize14(expected)


@pytest.fixture(scope="module")
def hard_set(tmp_path_factory):
    d = tmp_path_factory.mktemp("syn100")
    make_dataset(d, n=100, seed=1234)
    return d


@pytest.mark.parametrize("name", ["0053.jpg", "0092.jpg"])
def test_blurred_thumbnail_is_candidate(hard_set, name):
    # código borrado/reduzido tem poucas alternâncias visíveis (14–22); era descartado
    from gtin_capture.engine.detect import find_candidates
    from gtin_capture.engine.preprocess import prepare

    assert find_candidates(prepare(Image.open(hard_set / name)), NEVER)


@pytest.mark.ocr
def test_last_resort_weak_candidates(hard_set):
    # 0049: borrão forte + reflexo, nota 0,15; só a segunda passada (regiões fracas) acha
    import csv as _csv

    rows = {r["file"]: r for r in _csv.DictReader(open(hard_set / "labels.csv", encoding="utf-8"))}
    res = pipeline.scan(Image.open(hard_set / "0049.jpg").convert("RGB"), "full", NEVER)
    assert res.status == "ok"
    assert normalize14(res.reads[0].code) == normalize14(rows["0049.jpg"]["gtin"])
    assert res.reads[0].confidence == "medium"

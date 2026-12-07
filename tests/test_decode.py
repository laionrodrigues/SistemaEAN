import cv2
import numpy as np
from PIL import Image, ImageDraw

from gtin_capture.engine.decode import barcode_confidence, decode_crop, decode_whole
from tests.helpers import scene
from tools.barcode_render import _itf_runs, render_barcode

NEVER = lambda: False  # noqa: E731


def _bgr(img: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def test_confidence_rules():
    assert barcode_confidence({"7891000315507": 3}) == ("7891000315507", "high")
    assert barcode_confidence({"7891000315507": 1}) == ("7891000315507", "medium")
    assert barcode_confidence({"7891000315507": 3, "96385074": 1}) == ("7891000315507", "medium")
    assert barcode_confidence({}) is None


def test_decode_clean_crop_high():
    crop = _bgr(render_barcode("7891000315507", "EAN13"))
    assert barcode_confidence(decode_crop(crop, NEVER)) == ("7891000315507", "high")


def test_decode_upca_and_ean8():
    # zxing-cpp relata UPC-A como EAN-13 com zero à esquerda (o símbolo é idêntico); a 9.7 copiava assim
    assert barcode_confidence(decode_crop(_bgr(render_barcode("036000291452", "UPCA")), NEVER))[0] == "0036000291452"
    assert barcode_confidence(decode_crop(_bgr(render_barcode("96385074", "EAN8")), NEVER))[0] == "96385074"


def test_itf_wrong_length_ignored():
    runs = _itf_runs("123457")
    width = (sum(w for w, _ in runs) + 24) * 3
    img = Image.new("RGB", (width, 160), "white")
    d = ImageDraw.Draw(img)
    x = 36
    for w, black in runs:
        if black:
            d.rectangle([x, 10, x + w * 3 - 1, 150], fill="black")
        x += w * 3
    votes = decode_crop(_bgr(img), NEVER)
    assert "123457" not in votes
    assert all(len(c) in (8, 12, 13, 14) for c in votes)


def test_decode_whole_returns_boxes():
    votes, boxes = decode_whole(_bgr(scene()), NEVER)
    assert votes.get("7891000315507", 0) >= 1
    x1, y1, x2, y2 = boxes["7891000315507"]
    assert x1 < 800 < x2 and y1 < 500 < y2


def test_cancel_returns_empty():
    assert decode_crop(_bgr(render_barcode("7891000315507", "EAN13")), lambda: True) == {}

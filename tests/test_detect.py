import cv2
import numpy as np
from PIL import Image, ImageDraw

from gtin_capture.engine.detect import MIN_SCORE, find_candidates, rectify
from gtin_capture.engine.preprocess import prepare, variants
from tests.helpers import code_center, scene
from tools.barcode_render import _font

NEVER = lambda: False  # noqa: E731


def _contains(quad, pt):
    return cv2.pointPolygonTest(quad.astype(np.float32).reshape(-1, 1, 2), pt, False) >= 0


def test_finds_rotated_code():
    img = prepare(scene(angle=37))
    cands = find_candidates(img, NEVER)
    assert cands, "nenhum candidato"
    center = code_center(angle=37)
    assert any(_contains(c.quad, center) for c in cands)


def test_rectify_makes_bars_vertical():
    img = prepare(scene(angle=37))
    cand = next(c for c in find_candidates(img, NEVER) if _contains(c.quad, code_center(angle=37)))
    crop = cv2.cvtColor(rectify(img, cand), cv2.COLOR_BGR2GRAY).astype(np.float32)
    h = crop.shape[0]
    band = crop[int(h * 0.3):int(h * 0.6)]
    # barras verticais: a intensidade varia muito ao longo de x e pouco ao longo de y
    var_along_x = np.var(band.mean(axis=0))
    var_along_y = np.var(band.mean(axis=1))
    assert var_along_x > 4 * var_along_y


def test_no_candidate_on_plain_text():
    canvas = Image.new("RGB", (1400, 1000), (230, 225, 210))
    d = ImageDraw.Draw(canvas)
    for i in range(12):
        d.text((60, 60 + i * 70), f"Produto natural lote {7891000315507 + i} validade 12/2027", fill=(20, 20, 20), font=_font(30))
    cands = find_candidates(prepare(canvas), NEVER)
    assert all(c.score < MIN_SCORE for c in cands)


def test_cancel_stops():
    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return True

    assert find_candidates(prepare(scene()), cancel) == []
    assert calls["n"] <= 2


def test_huge_image_downscaled():
    big = Image.new("RGB", (9000, 6000), "white")
    arr = prepare(big)
    assert arr.shape[0] * arr.shape[1] <= 40_000_000
    assert arr.dtype == np.uint8 and arr.shape[2] == 3


def test_variants_cheap_first():
    crop = cv2.cvtColor(np.asarray(scene().crop((480, 380, 1060, 560))), cv2.COLOR_RGB2BGR)
    names = [n for n, _ in variants(crop)]
    assert names[0] == "original"
    assert len(names) >= 8
    assert len(set(names)) == len(names)

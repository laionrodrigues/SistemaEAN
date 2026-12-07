"""OCR restrito à faixa de dígitos logo abaixo (ou acima) das barras."""
from __future__ import annotations

import logging
import re
import threading
from typing import Callable

import cv2
import numpy as np

from .gtin import is_valid_gtin

BAND_HEIGHT = 0.42  # fração da altura das barras
BAND_MARGIN_X = 0.15  # o 1º dígito do EAN-13 fica fora das barras, à esquerda
WIDTH_RATIO = (0.60, 1.15)  # largura do texto / largura das barras

_ENGINE = None
_LOCK = threading.Lock()
_NON_DIGIT = re.compile(r"\D")


def get_engine():
    """RapidOCR com os modelos embutidos no pacote (nunca baixa nada)."""
    global _ENGINE
    with _LOCK:
        if _ENGINE is None:
            from rapidocr import RapidOCR
            try:
                _ENGINE = RapidOCR(params={"Global.log_level": "error"})
            except Exception:
                _ENGINE = RapidOCR()
            logging.getLogger("RapidOCR").setLevel(logging.ERROR)
    return _ENGINE


def _run(img: np.ndarray) -> list[tuple[str, float, float]]:
    """Retorna (dígitos, x_min, x_max) por caixa de texto, nas coordenadas de img."""
    try:
        res = get_engine()(img)
    except Exception:
        return []
    txts = list(getattr(res, "txts", None) or [])
    boxes = getattr(res, "boxes", None)
    out = []
    for i, t in enumerate(txts):
        digits = _NON_DIGIT.sub("", str(t))
        if not digits or boxes is None:
            continue
        b = np.asarray(boxes[i], np.float32).reshape(-1, 2)
        out.append((digits, float(b[:, 0].min()), float(b[:, 0].max())))
    return out


def _band_candidates(band: np.ndarray, bar_width: float) -> set[str]:
    h, w = band.shape[:2]
    if h < 4 or w < 10:
        return set()
    scale = max(1.0, 72.0 / h)
    pad = 16
    img = cv2.resize(band, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    img = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    parts = sorted(_run(img), key=lambda p: p[1])
    if not parts:
        return set()
    to_band = lambda x: (x - pad) / scale  # noqa: E731
    lo, hi = bar_width * WIDTH_RATIO[0], bar_width * WIDTH_RATIO[1]
    found: set[str] = set()
    options = [(p[0], p[1], p[2]) for p in parts]
    joined = "".join(p[0] for p in parts)
    options.append((joined, parts[0][1], parts[-1][2]))
    for digits, x1, x2 in options:
        span = to_band(x2) - to_band(x1)
        if len(digits) in (8, 12, 13, 14) and is_valid_gtin(digits) and lo <= span <= hi:
            found.add(digits)
    return found


def ocr_band(rectified: np.ndarray, bars_box: tuple[int, int, int, int], cancel: Callable[[], bool]) -> str | None:
    if cancel():
        return None
    H, W = rectified.shape[:2]
    x1, y1, x2, y2 = bars_box
    bw, bh = x2 - x1, y2 - y1
    if bw <= 0 or bh <= 0:
        return None
    bx1 = max(0, int(x1 - BAND_MARGIN_X * bw))
    bx2 = min(W, int(x2 + BAND_MARGIN_X * bw))
    band_h = int(BAND_HEIGHT * bh)
    below = rectified[y2:min(H, y2 + band_h), bx1:bx2]
    above = rectified[max(0, y1 - band_h):y1, bx1:bx2]

    found: set[str] = set()
    for band in (below, cv2.rotate(above, cv2.ROTATE_180) if above.size else above):
        if cancel():
            return None
        if band.size:
            found |= _band_candidates(band, bw)
        if found:
            break
    if not found:
        for band in (cv2.rotate(below, cv2.ROTATE_180) if below.size else below, above):
            if cancel():
                return None
            if band.size:
                found |= _band_candidates(band, bw)
    return found.pop() if len(found) == 1 else None

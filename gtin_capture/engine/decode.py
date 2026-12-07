"""Leitura das barras com zxing-cpp e votação entre variações."""
from __future__ import annotations

from typing import Callable

import cv2
import numpy as np
import zxingcpp

from .gtin import expand_upce, is_valid_gtin
from .preprocess import variants
from .types import Confidence

_FORMATS = (zxingcpp.BarcodeFormat.EANUPC, zxingcpp.BarcodeFormat.ITF)


_BASE = {"original", "gray", "clahe", "unsharp", "deglare", "close_v"}
_BINARY = {"otsu", "adaptive", "deglare_otsu"}


def family(variant: str) -> str:
    """Variações quase iguais formam uma família; só famílias diferentes contam como leituras independentes."""
    if variant in _BASE:
        return "base"
    if variant in _BINARY:
        return "binary"
    return variant.split("_")[0]  # x2, x3, x4, half


def _is_upce(result) -> bool:
    return "UPCE" in str(getattr(result, "format", "")).upper().replace("-", "").replace("_", "")


def _code_from(result, allow_upce: bool = True) -> str | None:
    text = str(getattr(result, "text", "") or "").strip()
    fmt = str(getattr(result, "format", "")).upper().replace("-", "").replace("_", "")
    if "UPCE" in fmt:
        # UPC-E é raro e o zxing acha UPC-E falsos dentro de faixas de um EAN-13
        if not allow_upce:
            return None
        if len(text) == 8:
            text = expand_upce(text) or ""
    if "ITF" in fmt and len(text) != 14:
        return None
    return text if is_valid_gtin(text) else None


def _read(img: np.ndarray, **kw) -> list:
    try:
        return zxingcpp.read_barcodes(np.ascontiguousarray(img), formats=_FORMATS, **kw)
    except Exception:
        return []


def _box(result, scale: float) -> tuple[int, int, int, int]:
    p = result.position
    xs = [p.top_left.x, p.top_right.x, p.bottom_left.x, p.bottom_right.x]
    ys = [p.top_left.y, p.top_right.y, p.bottom_left.y, p.bottom_right.y]
    return (int(min(xs) / scale), int(min(ys) / scale), int(max(xs) / scale), int(max(ys) / scale))


def decode_whole(img: np.ndarray, cancel: Callable[[], bool]) -> tuple[dict[str, int], dict[str, tuple[int, int, int, int]]]:
    """zxing na imagem inteira em 1x, 0.5x e 2x (2x só se a imagem for pequena)."""
    votes: dict[str, int] = {}
    boxes: dict[str, tuple[int, int, int, int]] = {}
    h, w = img.shape[:2]
    scales = [1.0, 0.5] + ([2.0] if max(h, w) <= 1400 else [])
    for s in scales:
        if cancel():
            return {}, {}
        im = img if s == 1.0 else cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        for r in _read(im):
            code = _code_from(r, allow_upce=False)
            if code:
                votes[code] = votes.get(code, 0) + 1
                boxes.setdefault(code, _box(r, s))
    return votes, boxes


def decode_crop(crop: np.ndarray, cancel: Callable[[], bool], early_stop: int = 2,
                upce: set[str] | None = None) -> dict[str, int]:
    """Votos = número de FAMÍLIAS de variações que leram o código (não de variações).

    Códigos lidos como UPC-E são anotados em `upce` (nunca passam de confiança média).
    """
    families: dict[str, set[str]] = {}
    for name, var in variants(crop):
        if cancel():
            return {}
        fam = family(name)
        for r in _read(var, try_rotate=True, try_downscale=True):
            code = _code_from(r)
            if code:
                families.setdefault(code, set()).add(fam)
                if upce is not None and _is_upce(r):
                    upce.add(code)
        if len(families) == 1 and len(next(iter(families.values()))) >= early_stop:
            break
    return {code: len(f) for code, f in families.items()}


def barcode_confidence(votes: dict[str, int], upce: set[str] | frozenset = frozenset()) -> tuple[str, Confidence] | None:
    if not votes:
        return None
    best = max(votes, key=lambda c: (votes[c], len(c)))
    if len(votes) == 1 and votes[best] >= 2 and best not in upce:
        return best, "high"
    return best, "medium"

"""Pipeline de leitura: barras primeiro, OCR restrito como último recurso."""
from __future__ import annotations

import time
from typing import Callable, Literal

import cv2
import numpy as np
from PIL import Image

from .decode import barcode_confidence, decode_crop, decode_whole
from .detect import WEAK_MIN_SCORE, Candidate, _iou, bars_box, find_candidates, rectify
from .gtin import normalize14
from .ocr import ocr_band
from .preprocess import prepare
from .types import Read, ScanResult

_RANK = {("barcode", "high"): 3, ("barcode", "medium"): 2, ("ocr", "medium"): 1, ("ocr", "high"): 1}


class _Cancelled(Exception):
    pass


def _png(img: np.ndarray, max_side: int = 900) -> bytes:
    h, w = img.shape[:2]
    if max(h, w) > max_side:
        f = max_side / max(h, w)
        img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", img)
    return buf.tobytes() if ok else b""


def _bbox(quad: np.ndarray, w: int, h: int) -> tuple[int, int, int, int]:
    x1, y1 = quad.min(0)
    x2, y2 = quad.max(0)
    return int(max(0, x1)), int(max(0, y1)), int(min(w, x2)), int(min(h, y2))


def _pad_crop(img: np.ndarray, box: tuple[int, int, int, int], pad: float = 0.25) -> np.ndarray:
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    px, py = int((x2 - x1) * pad), int((y2 - y1) * pad)
    return img[max(0, y1 - py):min(h, y2 + py), max(0, x1 - px):min(w, x2 + px)]


def _whole_candidate(img: np.ndarray) -> Candidate:
    """A seleção inteira como candidato (modo região), com a orientação das barras estimada."""
    h, w = img.shape[:2]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    theta = 0.5 * np.degrees(np.arctan2(2 * float((gx * gy).sum()), float((gx * gx).sum() - (gy * gy).sum())))
    quad = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    return Candidate(quad=quad, angle=float(theta), score=1.0)


def _scan(image: Image.Image, mode: str, cancel: Callable[[], bool]) -> list[Read]:
    def check():
        if cancel():
            raise _Cancelled

    check()
    img = prepare(image)
    h, w = img.shape[:2]
    reads: list[Read] = []

    if mode == "full":
        votes, boxes = decode_whole(img, cancel)
        check()
        conf = barcode_confidence(votes)
        if conf and conf[1] == "high":
            code = conf[0]
            return [Read(code, "barcode", "high", boxes[code], _png(_pad_crop(img, boxes[code])))]
        for code, n in votes.items():
            reads.append(Read(code, "barcode", "medium", boxes[code], _png(_pad_crop(img, boxes[code]))))

    if mode == "region":
        check()
        upce_r: set[str] = set()
        votes = decode_crop(img, cancel, upce=upce_r)
        conf = barcode_confidence(votes, upce_r)
        if conf:
            reads.append(Read(conf[0], "barcode", conf[1], (0, 0, w, h), _png(img)))
            if conf[1] == "high":
                return reads

    check()
    cands = find_candidates(img, cancel)
    if mode == "region":
        cands = [_whole_candidate(img)] + cands
    check()

    pending_ocr: list[tuple[np.ndarray, tuple[int, int, int, int]]] = []
    for cand in cands:
        check()
        crop = rectify(img, cand)
        box = _bbox(cand.quad, w, h)
        upce: set[str] = set()
        conf = barcode_confidence(decode_crop(crop, cancel, upce=upce), upce)
        check()
        if conf:
            reads.append(Read(conf[0], "barcode", conf[1], box, _png(crop)))
        else:
            pending_ocr.append((crop, box))

    if not any(r.method == "barcode" for r in reads):
        for crop, box in pending_ocr:
            check()
            code = ocr_band(crop, bars_box(crop), cancel)
            check()
            if code:
                reads.append(Read(code, "ocr", "medium", box, _png(crop)))

    if not reads:
        # último recurso (como a 9.7): regiões fracas que a 1ª passada descartou; resultado sempre "média"
        seen = [c.quad for c in cands]
        weak = [c for c in find_candidates(img, cancel, max_candidates=8, min_score=WEAK_MIN_SCORE)
                if all(_iou(c.quad, q) < 0.4 for q in seen)][:3]
        for cand in weak:
            check()
            crop = rectify(img, cand)
            box = _bbox(cand.quad, w, h)
            conf = barcode_confidence(decode_crop(crop, cancel))
            check()
            code = conf[0] if conf else ocr_band(crop, bars_box(crop), cancel)
            check()
            if code:
                reads.append(Read(code, "barcode" if conf else "ocr", "medium", box, _png(crop)))
    return reads


def _merge(reads: list[Read]) -> list[Read]:
    best: dict[str, Read] = {}
    for r in reads:
        k = normalize14(r.code)
        if k not in best or _RANK[(r.method, r.confidence)] > _RANK[(best[k].method, best[k].confidence)]:
            best[k] = r
    return sorted(best.values(), key=lambda r: -_RANK[(r.method, r.confidence)])


def scan(image: Image.Image, mode: Literal["full", "region"], cancel: Callable[[], bool]) -> ScanResult:
    t0 = time.perf_counter()
    try:
        reads = _merge(_scan(image, mode, cancel))
    except _Cancelled:
        return ScanResult("cancelled", [], time.perf_counter() - t0, "Leitura cancelada.")
    except Exception as exc:  # noqa: BLE001 - devolvido à interface e registrado no log
        import logging
        logging.getLogger("gtin.pipeline").exception("falha na leitura")
        return ScanResult("error", [], time.perf_counter() - t0, f"Erro na leitura: {exc}")
    elapsed = time.perf_counter() - t0
    if not reads:
        return ScanResult("not_found", [], elapsed)
    high = [r for r in reads if r.confidence == "high"]
    barcode = [r for r in reads if r.method == "barcode"]
    if len(high) == 1 and len(barcode) == 1:
        return ScanResult("ok", high, elapsed)
    if len(reads) == 1:
        return ScanResult("ok", reads, elapsed)
    if len(high) == 1 and all(r.method == "ocr" for r in reads if r is not high[0]):
        return ScanResult("ok", high, elapsed)
    return ScanResult("ambiguous", reads, elapsed)

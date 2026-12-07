"""OCR restrito à faixa de dígitos logo abaixo (ou acima) das barras."""
from __future__ import annotations

import logging
import os
import re
import threading
from typing import Callable

import cv2
import numpy as np

from .gtin import is_valid_gtin

BAND_MARGIN_X = 0.15  # o 1º dígito do EAN-13 fica fora das barras, à esquerda
WIDTH_RATIO = (0.45, 1.15)  # largura do texto / largura das barras (EAN-8 e fontes estreitas ~0.5)

OCR_THREADS = max(1, min(4, os.cpu_count() or 1))  # mais threads só disputam núcleos lentos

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
                _ENGINE = RapidOCR(params={"Global.log_level": "error",
                                           "EngineConfig.onnxruntime.intra_op_num_threads": OCR_THREADS,
                                           "EngineConfig.onnxruntime.inter_op_num_threads": 1})
            except Exception:
                _ENGINE = RapidOCR()
            logging.getLogger("RapidOCR").setLevel(logging.ERROR)
    return _ENGINE


def _run(img: np.ndarray) -> list[tuple[str, float, float, float, float]]:
    """(dígitos, x_min, x_max, y_centro, altura) por caixa de texto, nas coordenadas de img."""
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
        out.append((digits, float(b[:, 0].min()), float(b[:, 0].max()),
                    float(b[:, 1].mean()), float(b[:, 1].max() - b[:, 1].min())))
    return out


def _lines(parts):
    """Agrupa caixas na mesma linha (o OCR às vezes quebra o número em pedaços)."""
    lines: list[list] = []
    for p in sorted(parts, key=lambda p: p[3]):
        for line in lines:
            if abs(line[0][3] - p[3]) < max(line[0][4], p[4]) * 0.6:
                line.append(p)
                break
        else:
            lines.append([p])
    return [sorted(line, key=lambda p: p[1]) for line in lines]


def _crop_candidates(crop: np.ndarray, bars_x: tuple[int, int]) -> set[str]:
    """Lê o recorte do código e aceita só números alinhados às barras e com largura compatível."""
    h, w = crop.shape[:2]
    scale = max(1.0, 240.0 / h) if h < 240 else min(1.0, 1400.0 / w)
    img = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) if scale != 1.0 else crop
    # sem borda artificial: uma moldura branca faz o detector de texto do RapidOCR não achar nada
    parts = [(d, x1 / scale, x2 / scale, yc / scale, hh / scale) for d, x1, x2, yc, hh in _run(img)]
    bx1, bx2 = bars_x
    bw = bx2 - bx1
    lo, hi = bw * WIDTH_RATIO[0], bw * WIDTH_RATIO[1]
    left, right = bx1 - BAND_MARGIN_X * bw, bx2 + BAND_MARGIN_X * bw
    found: set[str] = set()
    for line in _lines(parts):
        options = [(p[0], p[1], p[2]) for p in line]
        if len(line) > 1:
            options.append(("".join(p[0] for p in line), line[0][1], line[-1][2]))
        for digits, x1, x2 in options:
            center = (x1 + x2) / 2
            if (len(digits) in (8, 12, 13, 14) and is_valid_gtin(digits) and lo <= x2 - x1 <= hi
                    and bx1 <= center <= bx2 and x1 >= left and x2 <= right):
                found.add(digits)
    return found


def ocr_band(rectified: np.ndarray, bars_box: tuple[int, int, int, int], cancel: Callable[[], bool]) -> str | None:
    """OCR só dentro do recorte retificado do código (nunca na imagem inteira).

    Aceita um número de 8/12/13/14 dígitos com dígito verificador válido, centrado nas barras e com
    largura entre 45% e 115% da largura das barras. Tenta também o recorte girado 180°.
    """
    if cancel():
        return None
    W = rectified.shape[1]
    x1, _y1, x2, _y2 = bars_box
    if x2 - x1 <= 0:
        return None
    found = _crop_candidates(rectified, (x1, x2))
    if not found:
        if cancel():
            return None
        found = _crop_candidates(cv2.rotate(rectified, cv2.ROTATE_180), (W - x2, W - x1))
    if cancel():
        return None
    return found.pop() if len(found) == 1 else None

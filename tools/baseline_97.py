"""Reimplementação aproximada do motor da 9.7, para comparação.

Reconstruída a partir do bytecode da 9.7 (nomes de funções, constantes e chamadas):
1) localiza regiões (OpenCV BarcodeDetector + gradiente Sobel) em 0/90/180/270 graus;
2) zxing em variações (cinza, unsharp, CLAHE, Otsu, adaptativo, zoom) e 4 rotações;
3) se falhar, OCR no recorte inteiro e aceita o primeiro número 8/12/13/14 dígitos válido;
4) sem região, não usa OCR. Toda leitura é aceita sem confirmação.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import cv2
import numpy as np
import zxingcpp
from PIL import Image, ImageFilter, ImageOps

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gtin_capture.engine.gtin import is_valid_gtin  # noqa: E402

_OCR = None
_GROUPED = re.compile(r"(?<!\d)(?:\d[\s.\-]*){8,14}(?!\d)")


def _ocr():
    global _OCR
    if _OCR is None:
        from rapidocr import RapidOCR
        _OCR = RapidOCR()
    return _OCR


def extract_gtins(text: str) -> list[str]:
    found = set()
    for m in _GROUPED.findall(text):
        digits = re.sub(r"\D", "", m)
        if is_valid_gtin(digits):
            found.add(digits)
    return sorted(found, key=lambda c: (-len(c), c))


def _iou(a, b) -> float:
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def _regions(img: Image.Image) -> list[tuple[int, int, int, int]]:
    arr = np.asarray(img)
    h, w = arr.shape[:2]
    boxes: list[tuple[float, tuple[int, int, int, int]]] = []
    det = cv2.barcode_BarcodeDetector()
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    try:
        ok, pts = det.detectMulti(bgr)
    except Exception:
        ok, pts = False, None
    if ok and pts is not None:
        for quad in np.asarray(pts).reshape(-1, 4, 2):
            x1, y1 = quad.min(0)
            x2, y2 = quad.max(0)
            mx, my = (x2 - x1) * 0.15, (y2 - y1) * 0.6
            boxes.append((2.0, (int(max(0, x1 - mx)), int(max(0, y1 - my)), int(min(w, x2 + mx)), int(min(h, y2 + my)))))

    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    scale = min(1.0, 1200 / max(h, w))
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    for transpose in (False, True):
        g = small.T if transpose else small
        gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=-1)
        gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=-1)
        grad = cv2.convertScaleAbs(cv2.subtract(gx, gy))
        blur = cv2.GaussianBlur(grad, (9, 9), 0)
        _, th = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        closed = cv2.morphologyEx(th, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (21, 7)))
        closed = cv2.dilate(cv2.erode(closed, None, iterations=4), None, iterations=4)
        cnts, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in sorted(cnts, key=cv2.contourArea, reverse=True)[:4]:
            x, y, cw, ch = cv2.boundingRect(c)
            if transpose:
                x, y, cw, ch = y, x, ch, cw
            if cw * ch < 400:
                continue
            x1, y1, x2, y2 = x / scale, y / scale, (x + cw) / scale, (y + ch) / scale
            mx, my = (x2 - x1) * 0.15, (y2 - y1) * 0.4
            boxes.append((cv2.contourArea(c) / (cw * ch + 1), (int(max(0, x1 - mx)), int(max(0, y1 - my)), int(min(w, x2 + mx)), int(min(h, y2 + my)))))

    boxes.sort(key=lambda b: -b[0])
    kept: list[tuple[int, int, int, int]] = []
    for _, b in boxes:
        if all(_iou(b, k) < 0.5 for k in kept):
            kept.append(b)
    return kept[:6]


def _variants(crop: Image.Image) -> list[Image.Image]:
    out = [crop]
    gray = ImageOps.autocontrast(ImageOps.grayscale(crop))
    out.append(gray)
    out.append(gray.filter(ImageFilter.UnsharpMask(radius=2, percent=180, threshold=2)))
    g = np.asarray(gray)
    out.append(Image.fromarray(cv2.createCLAHE(2.0, (8, 8)).apply(g)))
    out.append(Image.fromarray(cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]))
    out.append(Image.fromarray(cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 5)))
    if max(crop.width, crop.height) < 900:
        out.extend(v.resize((v.width * 2, v.height * 2), Image.Resampling.LANCZOS) for v in list(out[:3]))
    return out


def _decode(crop: Image.Image) -> str | None:
    votes: dict[str, int] = {}
    for angle in (0, 90, 180, 270):
        rot = crop.rotate(angle, expand=True, fillcolor="white")
        for v in _variants(rot):
            try:
                res = zxingcpp.read_barcodes(np.asarray(v))
            except Exception:
                continue
            for r in res:
                code = str(getattr(r, "text", "")).strip()
                if is_valid_gtin(code):
                    votes[code] = votes.get(code, 0) + 1
        if votes:
            break
    return max(votes, key=lambda c: (votes[c], len(c))) if votes else None


def _ocr_crop(crop: Image.Image) -> str | None:
    for angle in (0, 180, 90, 270):
        rot = crop.rotate(angle, expand=True, fillcolor="white")
        if max(rot.size) < 900:
            f = 900 / max(rot.size)
            rot = rot.resize((int(rot.width * f), int(rot.height * f)), Image.Resampling.LANCZOS)
        try:
            res = _ocr()(np.asarray(rot))
        except Exception:
            continue
        txts = list(getattr(res, "txts", None) or [])
        found = extract_gtins(" ".join(txts)) or [c for t in txts for c in extract_gtins(t)]
        if found:
            return found[0]
    return None


def scan_97(image: Image.Image) -> str | None:
    img = ImageOps.exif_transpose(image).convert("RGB")
    regions = _regions(img)
    for box in regions:
        code = _decode(img.crop(box))
        if code:
            return code
    for box in regions:
        code = _ocr_crop(img.crop(box))
        if code:
            return code
    return None

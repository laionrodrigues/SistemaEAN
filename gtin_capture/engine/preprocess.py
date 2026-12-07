"""Preparação da imagem de entrada e variações de pré-processamento de recortes."""
from __future__ import annotations

from typing import Iterator

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 40_000_000


def prepare(image: Image.Image) -> np.ndarray:
    """EXIF, RGB e redução acima de 40 MP. Devolve BGR uint8 contíguo."""
    img = ImageOps.exif_transpose(image).convert("RGB")
    pixels = img.width * img.height
    if pixels > MAX_PIXELS:
        f = (MAX_PIXELS / pixels) ** 0.5
        img = img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))), Image.Resampling.LANCZOS)
    return np.ascontiguousarray(cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR))


def _gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _unsharp(g: np.ndarray) -> np.ndarray:
    blur = cv2.GaussianBlur(g, (0, 0), 2.0)
    return cv2.addWeighted(g, 2.2, blur, -1.2, 0)


def _deglare(g: np.ndarray) -> np.ndarray:
    """Divide pelo fundo desfocado: compensa reflexo e sombra."""
    bg = cv2.GaussianBlur(g, (0, 0), max(g.shape) / 12)
    norm = cv2.divide(g, bg, scale=200)
    return cv2.normalize(norm, None, 0, 255, cv2.NORM_MINMAX)


def variants(crop: np.ndarray) -> Iterator[tuple[str, np.ndarray]]:
    """Variações do recorte, baratas primeiro e com famílias intercaladas.

    A votação conta famílias (ver decode.family): intercalar faz duas famílias diferentes
    aparecerem logo, e um código legível para cedo.
    """
    yield "original", crop  # família base
    g = _gray(crop)
    yield "otsu", cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]  # família binária
    small = cv2.resize(g, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    if min(small.shape) >= 40:
        yield "half", small  # família half (barata)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(g)
    yield "clahe", clahe
    block = max(15, (min(g.shape) // 8) | 1)
    yield "adaptive", cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block, 7)
    sharp = _unsharp(g)
    yield "unsharp", sharp
    deglare = _deglare(g)
    yield "deglare", deglare
    yield "deglare_otsu", cv2.threshold(deglare, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 7))
    yield "close_v", cv2.morphologyEx(sharp, cv2.MORPH_CLOSE, kernel)
    yield "gray", g

    scales = [2, 3] + ([4] if min(g.shape) < 120 else [])
    for s in scales:
        if max(g.shape) * s > 4000:
            continue
        up = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        yield f"x{s}", up
        yield f"x{s}_unsharp", _unsharp(up)
        yield f"x{s}_otsu", cv2.threshold(up, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]

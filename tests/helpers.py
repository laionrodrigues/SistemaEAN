"""Montagem de imagens de teste a partir do renderizador sintético."""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageDraw

from tools.barcode_render import _font, render_barcode


def scene(code="7891000315507", fmt="EAN13", size=(1600, 1200), at=(500, 400), width=520,
          angle=0.0, decoy=None, blur=0.0, erase_bars=0.0, upside_down=False, bg=(200, 180, 150)):
    """Código colado num fundo, com rotação/desfoque opcionais. Retorna PIL RGB."""
    canvas = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(canvas)
    draw.text((40, 40), "Ingredientes: farinha, açúcar. Lote 2231", fill=(30, 30, 30), font=_font(28))
    bc = render_barcode(code, fmt, module_px=3)
    bc = bc.resize((width, int(bc.height * width / bc.width)), Image.Resampling.LANCZOS)
    if erase_bars:
        d = ImageDraw.Draw(bc)
        bar_h = int(bc.height * 0.78)
        d.rectangle([0, int(bar_h * (1 - erase_bars)), bc.width, bar_h], fill="white")
        d.rectangle([int(bc.width * 0.1), 0, int(bc.width * 0.9), bar_h], fill=None)
    if upside_down:
        bc = bc.rotate(180)
    canvas.paste(bc, at)
    if decoy:
        draw.text((at[0] + bc.width + 40, at[1] + bc.height // 2), decoy, fill=(0, 0, 0), font=_font(34))
    arr = np.asarray(canvas)
    if angle:
        h, w = arr.shape[:2]
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        arr = cv2.warpAffine(arr, m, (w, h), borderMode=cv2.BORDER_REPLICATE)
    if blur:
        arr = cv2.GaussianBlur(arr, (0, 0), blur)
    return Image.fromarray(np.ascontiguousarray(arr))


def code_center(at=(500, 400), width=520, size=(1600, 1200), angle=0.0):
    """Centro aproximado das barras após a rotação usada em scene()."""
    cx, cy = at[0] + width / 2, at[1] + width * 0.2
    if not angle:
        return cx, cy
    w, h = size
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    p = m @ np.array([cx, cy, 1.0])
    return float(p[0]), float(p[1])

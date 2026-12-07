"""Renderizador próprio de EAN-13, EAN-8, UPC-A e ITF-14 (sem dependências de terceiros)."""
from __future__ import annotations

from typing import Literal

from PIL import Image, ImageDraw, ImageFont

Format = Literal["EAN13", "EAN8", "UPCA", "ITF14"]

_L = ["0001101", "0011001", "0010011", "0111101", "0100011",
      "0110001", "0101111", "0111011", "0110111", "0001011"]
_R = ["".join("1" if b == "0" else "0" for b in p) for p in _L]
_G = [p[::-1] for p in _R]
_PARITY = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG",
           "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL"]
_ITF = ["NNWWN", "WNNNW", "NWNNW", "WWNNN", "NNWNW",
        "WNWNN", "NWWNN", "NNNWW", "WNNWN", "NWNWN"]


def _ean13_modules(code: str) -> str:
    first, left, right = int(code[0]), code[1:7], code[7:]
    parity = _PARITY[first]
    out = "101"
    for p, ch in zip(parity, left):
        out += (_L if p == "L" else _G)[int(ch)]
    out += "01010"
    out += "".join(_R[int(ch)] for ch in right)
    return out + "101"


def _ean8_modules(code: str) -> str:
    return ("101" + "".join(_L[int(c)] for c in code[:4]) + "01010"
            + "".join(_R[int(c)] for c in code[4:]) + "101")


def _itf_runs(code: str, wide: int = 3) -> list[tuple[int, int]]:
    """Lista de (largura em módulos, 1=barra/0=espaço)."""
    runs: list[tuple[int, int]] = [(1, 1), (1, 0), (1, 1), (1, 0)]
    for i in range(0, len(code), 2):
        bars, spaces = _ITF[int(code[i])], _ITF[int(code[i + 1])]
        for b, s in zip(bars, spaces):
            runs.append((wide if b == "W" else 1, 1))
            runs.append((wide if s == "W" else 1, 0))
    runs += [(wide, 1), (1, 0), (1, 1)]
    return runs


def _font(size: int) -> ImageFont.ImageFont:
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def render_barcode(code: str, fmt: Format, module_px: int = 3, with_text: bool = True) -> Image.Image:
    if fmt == "EAN13":
        runs = [(1, int(b)) for b in _ean13_modules(code)]
    elif fmt == "UPCA":
        runs = [(1, int(b)) for b in _ean13_modules("0" + code)]
    elif fmt == "EAN8":
        runs = [(1, int(b)) for b in _ean8_modules(code)]
    elif fmt == "ITF14":
        runs = _itf_runs(code)
    else:
        raise ValueError(fmt)

    quiet = 11 if fmt != "ITF14" else 12
    total = sum(w for w, _ in runs) + 2 * quiet
    width = total * module_px
    bar_h = max(40, int(width * (0.45 if fmt != "ITF14" else 0.3)))
    text_h = int(bar_h * 0.28) if with_text else 0
    img = Image.new("L", (width, bar_h + text_h + module_px * 4), 255)
    draw = ImageDraw.Draw(img)
    x = quiet * module_px
    for w, black in runs:
        if black:
            draw.rectangle([x, module_px * 2, x + w * module_px - 1, module_px * 2 + bar_h], fill=0)
        x += w * module_px
    if with_text:
        font = _font(max(10, int(text_h * 0.9)))
        text_w = draw.textlength(code, font=font)
        draw.text(((width - text_w) / 2, module_px * 2 + bar_h + 1), code, fill=0, font=font)
    return img.convert("RGB")

"""Carregamento de imagens: rotação do celular (EXIF) e redução de fotos gigantes.

Todas as entradas (arquivo arrastado, importação, imagem copiada, print) passam por aqui
antes de ir para o motor, para que o recorte mostrado ao operador saia na posição certa
e uma foto de 100 MP não congele a janela.
"""
from __future__ import annotations

import warnings
from pathlib import Path

from PIL import Image, ImageOps

MAX_PIXELS = 40_000_000


class ImageTooLarge(Exception):
    """Imagem grande demais para abrir com segurança."""


def _shrink(img: Image.Image) -> Image.Image:
    pixels = img.width * img.height
    if pixels <= MAX_PIXELS:
        return img
    f = (MAX_PIXELS / pixels) ** 0.5
    return img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))), Image.Resampling.LANCZOS)


def normalize(img: Image.Image) -> Image.Image:
    """Aplica a rotação EXIF, converte para RGB e reduz acima de 40 MP."""
    img = ImageOps.exif_transpose(img)
    return _shrink(img.convert("RGB"))


def load_image(path: Path) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(path) as im:
                if im.format == "JPEG" and im.width * im.height > MAX_PIXELS:
                    # decodifica direto numa escala menor (muito mais rápido que abrir inteiro e reduzir)
                    f = (MAX_PIXELS / (im.width * im.height)) ** 0.5
                    im.draft("RGB", (int(im.width * f), int(im.height * f)))
                return normalize(im)
    except Image.DecompressionBombError as exc:
        raise ImageTooLarge(str(exc)) from exc

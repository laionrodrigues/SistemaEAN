"""Tipos de resultado do motor de leitura."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Confidence = Literal["high", "medium"]
Status = Literal["ok", "ambiguous", "not_found", "cancelled", "timeout", "error"]


@dataclass
class Read:
    code: str  # dígitos como lidos (UPC-E já expandido)
    method: Literal["barcode", "ocr"]
    confidence: Confidence
    box: tuple[int, int, int, int]  # x1, y1, x2, y2 na imagem de entrada
    crop_png: bytes  # recorte do código (PNG), para o diálogo de confirmação


@dataclass
class ScanResult:
    status: Status
    reads: list[Read] = field(default_factory=list)
    elapsed: float = 0.0
    message: str = ""

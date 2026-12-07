"""'Salvar para teste' (conjunto real, pasta do usuário) e modo diagnóstico (recortes, 7 dias)."""
from __future__ import annotations

import csv
import time
from datetime import datetime
from pathlib import Path

from PIL import Image

FIELDS = ["file", "gtin", "format", "difficulty", "decoys", "upside_down"]


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def _unique(folder: Path, prefix: str, ext: str) -> Path:
    base = f"{prefix}-{_stamp()}"
    path, n = folder / f"{base}{ext}", 1
    while path.exists():
        path, n = folder / f"{base}-{n}{ext}", n + 1
    return path


def save_for_test(folder: Path, image: Image.Image, gtin: str) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = _unique(folder, "real", ".jpg")
    image.convert("RGB").save(path, "JPEG", quality=95)
    labels = folder / "labels.csv"
    new = not labels.exists()
    with open(labels, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"file": path.name, "gtin": gtin, "format": "", "difficulty": "real", "decoys": "", "upside_down": ""})
    return path


def save_diagnostic(folder: Path, crop: Image.Image) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = _unique(folder, "falha", ".png")
    crop.convert("RGB").save(path, "PNG")
    return path


def cleanup_diagnostic(folder: Path, days: int = 7) -> None:
    folder = Path(folder)
    if not folder.is_dir():
        return
    limit = time.time() - days * 86400
    for p in folder.glob("falha-*.png"):
        try:
            if p.stat().st_mtime < limit:
                p.unlink()
        except OSError:
            pass

"""Pasta de dados e gravação atômica."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def data_dir() -> Path:
    override = os.environ.get("GTIN_DATA_DIR")
    if override:
        base = Path(override)
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", str(Path.home()))) / "GTINCapturePro"
    else:
        base = Path.home() / ".gtin_capture_pro"
    base.mkdir(parents=True, exist_ok=True)
    return base


def atomic_write_text(path: Path, text: str) -> None:
    """Grava em .tmp e troca com os.replace; antes, guarda o arquivo atual em .bak."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    bak = path.with_name(path.name + ".bak")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    if path.exists():
        shutil.copy2(path, bak)
    os.replace(tmp, path)

"""Log rotativo em <dados>/logs/gtin.log. Nunca registra conteúdo de imagem ou da área de transferência."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from .paths import data_dir

_HANDLER: RotatingFileHandler | None = None


def setup_logging() -> None:
    global _HANDLER
    if _HANDLER is not None:
        return
    logs = data_dir() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    _HANDLER = RotatingFileHandler(logs / "gtin.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    _HANDLER.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(_HANDLER)
    root.setLevel(logging.INFO)


def teardown_logging() -> None:
    global _HANDLER
    if _HANDLER is not None:
        logging.getLogger().removeHandler(_HANDLER)
        _HANDLER.close()
        _HANDLER = None

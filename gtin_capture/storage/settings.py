"""Configurações da v10 em settings_v10.json."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, fields

from .paths import atomic_write_text, data_dir

FILE_NAME = "settings_v10.json"
log = logging.getLogger("gtin.settings")


@dataclass
class Settings:
    timeout_s: int = 13
    clipboard_text_capture: bool = True
    diagnostic_mode: bool = False
    test_save_dir: str = ""


def load_settings() -> Settings:
    path = data_dir() / FILE_NAME
    if not path.exists():
        return Settings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("settings não é um objeto")
    except Exception:
        log.exception("settings_v10.json inválido; usando padrões")
        return Settings()
    defaults = Settings()
    kwargs = {}
    for f in fields(Settings):
        value = raw.get(f.name, getattr(defaults, f.name))
        if not isinstance(value, type(getattr(defaults, f.name))):
            value = getattr(defaults, f.name)
        kwargs[f.name] = value
    return Settings(**kwargs)


def save_settings(s: Settings) -> None:
    atomic_write_text(data_dir() / FILE_NAME, json.dumps(asdict(s), ensure_ascii=False, indent=2))

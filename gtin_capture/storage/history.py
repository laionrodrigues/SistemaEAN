"""Histórico de GTINs da v10 (history_v10.json), com importação única da 9.7."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from ..engine.gtin import is_valid_gtin, normalize14
from .paths import atomic_write_text, data_dir

FILE_NAME = "history_v10.json"
LEGACY_FILE = "history.json"
log = logging.getLogger("gtin.history")


@dataclass
class Record:
    code: str
    source: str  # "F8", "Ctrl+F8", "F7", "Importação", "Ctrl+C", "Arrastar", "9.7"
    read_at: str  # ISO 8601 local
    confidence: str  # "high" | "medium" | "conferir"


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def _parse(text: str) -> list[Record]:
    raw = json.loads(text)
    if not isinstance(raw, list):
        raise ValueError("histórico não é uma lista")
    out = []
    for item in raw:
        if isinstance(item, dict) and is_valid_gtin(str(item.get("code", ""))):
            out.append(Record(code=str(item["code"]), source=str(item.get("source", "")),
                              read_at=str(item.get("read_at", "")), confidence=str(item.get("confidence", "high"))))
    return out


class History:
    def __init__(self) -> None:
        self.records: list[Record] = []
        self._keys: set[str] = set()

    @property
    def path(self) -> Path:
        return data_dir() / FILE_NAME

    def _set(self, records: list[Record]) -> None:
        self.records, self._keys = [], set()
        for r in records:
            self.add(r)

    def load(self) -> list[str]:
        """Carrega o histórico. Devolve avisos para mostrar no status."""
        warnings: list[str] = []
        path = self.path
        if not path.exists():
            legacy = data_dir() / LEGACY_FILE
            if legacy.exists():
                try:
                    items = json.loads(legacy.read_text(encoding="utf-8"))
                    imported = [Record(code=str(i.get("code", "")), source="9.7", read_at="", confidence="high")
                                for i in items if isinstance(i, dict) and is_valid_gtin(str(i.get("code", "")))]
                    self._set(imported)
                    if self.save():
                        warnings.append(f"{len(self.records)} GTIN(s) importado(s) da versão 9.7.")
                except Exception:
                    log.exception("falha ao importar history.json da 9.7")
                    warnings.append("Não foi possível importar o histórico da versão 9.7.")
            return warnings
        try:
            self._set(_parse(path.read_text(encoding="utf-8")))
            return warnings
        except Exception:
            log.exception("history_v10.json corrompido")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        corrupt = path.with_name(f"history.corrupt-{stamp}.json")
        try:
            os.replace(path, corrupt)
        except OSError:
            log.exception("não foi possível renomear o histórico corrompido")
        bak = path.with_name(path.name + ".bak")
        if bak.exists():
            try:
                self._set(_parse(bak.read_text(encoding="utf-8")))
                warnings.append("Histórico corrompido; recuperado do backup.")
                self.save()
                return warnings
            except Exception:
                log.exception("backup do histórico também inválido")
        warnings.append(f"Histórico corrompido; começando vazio (arquivo preservado em {corrupt.name}).")
        return warnings

    def add(self, rec: Record) -> bool:
        key = normalize14(rec.code)
        if key in self._keys:
            return False
        self._keys.add(key)
        self.records.append(rec)
        return True

    def contains(self, code: str) -> bool:
        return normalize14(code) in self._keys

    def remove(self, codes: list[str]) -> None:
        drop = {normalize14(c) for c in codes}
        self.records = [r for r in self.records if normalize14(r.code) not in drop]
        self._keys -= drop

    def clear(self) -> None:
        self.records, self._keys = [], set()

    def save(self) -> bool:
        try:
            text = json.dumps([asdict(r) for r in self.records], ensure_ascii=False, indent=2)
            atomic_write_text(self.path, text)
            return True
        except Exception:
            log.exception("falha ao gravar o histórico")
            return False

"""Regras da interface, sem widgets (testável sem Tk)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Union

from ..engine.gtin import clean_clipboard_text, is_valid_gtin
from ..engine.types import Read, ScanResult
from ..storage.history import History, Record, now_iso
from ..storage.settings import Settings

NOT_FOUND_HINT = "GTIN não identificado. Tente: clique direito na foto → Copiar imagem → F7"
SAVE_FAILED = " (histórico não foi salvo; nova tentativa no próximo)"


@dataclass
class Copied:
    code: str
    text: str


@dataclass
class NeedConfirm:
    read: Read
    source: str


@dataclass
class NeedChoice:
    reads: list[Read]
    source: str


@dataclass
class NotFound:
    hint: str


@dataclass
class Status:
    text: str
    state: str  # "normal" | "success" | "warning" | "danger" | "reading"


UiAction = Union[Copied, NeedConfirm, NeedChoice, NotFound, Status]


@dataclass
class _Batch:
    new: int = 0
    review: int = 0
    unread: list[str] = field(default_factory=list)


class Controller:
    def __init__(self, history: History, settings: Settings, set_clipboard: Callable[[str], None]) -> None:
        self.history = history
        self.settings = settings
        self._set_clipboard = set_clipboard
        self.last_copied: str | None = None
        self._batch = _Batch()

    def _copy(self, code: str) -> None:
        self.last_copied = code
        self._set_clipboard(code)

    def _accept(self, code: str, source: str, confidence: str) -> UiAction:
        added = self.history.add(Record(code=code, source=source, read_at=now_iso(), confidence=confidence))
        saved = self.history.save() if added else True
        try:
            self._copy(code)
        except OSError:
            # nunca dizer "copiado" quando não foi: o operador colaria o GTIN anterior
            return Status(f"{code} está na lista, mas NÃO foi copiado (área de transferência ocupada). "
                          "Use 'Copiar selecionados'.", "danger")
        text = f"GTIN copiado: {code}" if added else f"{code} já estava na lista — copiado."
        return Copied(code, text + ("" if saved else SAVE_FAILED))

    def on_result(self, source: str, result: ScanResult) -> UiAction:
        if result.status == "ok" and result.reads:
            r = result.reads[0]
            if r.confidence == "high":
                return self._accept(r.code, source, "high")
            return NeedConfirm(r, source)
        if result.status == "ambiguous":
            return NeedChoice(result.reads, source)
        if result.status == "cancelled":
            return Status("Leitura cancelada.", "warning")
        if result.status == "timeout":
            return Status(f"Tempo limite de {self.settings.timeout_s} segundos atingido. Leitura encerrada.", "warning")
        if result.status == "error":
            return Status(result.message or "Erro na leitura.", "danger")
        return NotFound(NOT_FOUND_HINT)

    def confirm(self, code: str, source: str) -> UiAction:
        """Chamado quando o operador confirma (ou corrige) uma leitura duvidosa."""
        code = code.strip()
        if not is_valid_gtin(code):
            return Status("Número inválido: confira os dígitos.", "danger")
        return self._accept(code, source, "medium")

    # --- importação em lote: nunca copia, nunca abre diálogo ---
    def start_batch(self) -> None:
        self._batch = _Batch()

    def on_batch_result(self, name: str, result: ScanResult) -> None:
        if result.status not in ("ok", "ambiguous") or not result.reads:
            self._batch.unread.append(name)
            return
        reads = result.reads if result.status == "ambiguous" else result.reads[:1]
        for r in reads:
            conf = "high" if (r.confidence == "high" and result.status == "ok") else "conferir"
            if self.history.add(Record(code=r.code, source="Importação", read_at=now_iso(), confidence=conf)):
                self._batch.new += 1  # novos no total; os "a conferir" são parte deles
                if conf == "conferir":
                    self._batch.review += 1
        self.history.save()

    def batch_summary(self) -> Status:
        b = self._batch
        text = f"Importação concluída: {b.new} novo(s), {b.review} a conferir, {len(b.unread)} não lido(s)"
        if b.unread:
            shown = ", ".join(b.unread[:5]) + ("…" if len(b.unread) > 5 else "")
            text += f": {shown}"
        state = "warning" if (b.review or b.unread) else "success"
        return Status(text if b.unread else text + ".", state)

    # --- Ctrl+C de texto ---
    def on_clipboard_text(self, text: str | None) -> Status | None:
        if not self.settings.clipboard_text_capture or not text:
            return None
        code = clean_clipboard_text(text)
        if code is None or code == self.last_copied:
            return None
        if self.history.add(Record(code=code, source="Ctrl+C", read_at=now_iso(), confidence="high")):
            saved = self.history.save()
            return Status(f"GTIN capturado pelo Ctrl+C: {code}" + ("" if saved else SAVE_FAILED), "success")
        return Status(f"{code} já estava na lista.", "warning")

"""Regras da interface, sem widgets (testável sem Tk)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Union

from ..engine.gtin import clean_clipboard_text, is_valid_gtin
from ..engine.types import Read, ScanResult
from ..storage.catalog import Catalog, Product
from ..storage.history import History, Record, now_iso
from ..storage.settings import Settings

NOT_FOUND_HINT = "GTIN não identificado. Tente: clique direito na foto → Copiar imagem → F7"
SAVE_FAILED = " (histórico não foi salvo; nova tentativa no próximo)"


@dataclass
class Copied:
    code: str
    text: str
    product: Product | None = None  # impostos cadastrados para este GTIN, se houver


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
    save_failed: bool = False
    skipped: list[str] | None = None  # preenchido quando o operador interrompe com F9


class Controller:
    def __init__(self, history: History, settings: Settings, set_clipboard: Callable[[str], None],
                 catalog: Catalog | None = None) -> None:
        self.history = history
        self.catalog = catalog
        self.settings = settings
        self._set_clipboard = set_clipboard
        self.last_copied: str | None = None
        self._batch = _Batch()
        self._review_crops: dict[str, bytes] = {}  # recortes dos itens "⚠ conferir" desta sessão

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
        product = self.lookup(code)
        if self.catalog is not None and product is None:
            text += " · sem impostos cadastrados"
        return Copied(code, text + ("" if saved else SAVE_FAILED), product)

    def lookup(self, code: str) -> Product | None:
        return self.catalog.get(code) if self.catalog is not None else None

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
                    self._review_crops[r.code] = r.crop_png
        if not self.history.save():
            self._batch.save_failed = True

    def cancel_batch(self, remaining: list[str]) -> None:
        self._batch.skipped = list(remaining)

    @staticmethod
    def _names(names: list[str]) -> str:
        return ", ".join(names[:5]) + ("…" if len(names) > 5 else "")

    def batch_summary(self) -> Status:
        b = self._batch
        head = "Importação interrompida (F9)" if b.skipped is not None else "Importação concluída"
        text = f"{head}: {b.new} novo(s), {b.review} a conferir, {len(b.unread)} não lido(s)"
        text += f": {self._names(b.unread)}" if b.unread else "."
        if b.skipped:
            text += f" {len(b.skipped)} não processado(s): {self._names(b.skipped)}"
        if b.save_failed:
            text += SAVE_FAILED
        state = "warning" if (b.review or b.unread or b.save_failed or b.skipped is not None) else "success"
        return Status(text, state)

    def review_crop(self, code: str) -> bytes:
        return self._review_crops.get(code, b"")

    def copy_all_codes(self) -> tuple[list[str], int]:
        """Códigos para 'Copiar todos': os "⚠ conferir" ficam de fora até serem conferidos."""
        codes = [r.code for r in self.history.records if r.confidence != "conferir"]
        return codes, len(self.history.records) - len(codes)

    def review(self, old_code: str, new_code: str) -> UiAction:
        """Confirma um item "⚠ conferir" do lote: troca no lugar e só depois de validar."""
        new_code = new_code.strip()
        if not is_valid_gtin(new_code):
            return Status("Número inválido: confira os dígitos.", "danger")
        idx = next((i for i, r in enumerate(self.history.records) if r.code == old_code), None)
        if idx is None:
            return Status(f"{old_code} não está mais na lista.", "warning")
        old = self.history.records[idx]
        self.history.remove([old_code])
        if not self.history.add(Record(code=new_code, source=old.source, read_at=old.read_at, confidence="medium")):
            # o código corrigido já existia na lista: só copia
            pass
        else:
            rec = self.history.records.pop()
            self.history.records.insert(idx, rec)
        saved = self.history.save()
        try:
            self._copy(new_code)
        except OSError:
            return Status(f"{new_code} conferido, mas NÃO foi copiado (área de transferência ocupada).", "danger")
        return Copied(new_code, f"GTIN conferido e copiado: {new_code}" + ("" if saved else SAVE_FAILED),
                      self.lookup(new_code))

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

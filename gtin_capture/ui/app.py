"""Orquestração: janelas, atalhos, motor de leitura e área de transferência."""
from __future__ import annotations

import io
import logging
import os
import queue
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from PIL import Image, ImageTk

from .. import __version__
from ..engine.gtin import is_valid_gtin, normalize14
from ..imageio import ImageTooLarge, load_image
from ..storage.catalog import Catalog
from ..storage.catalog_xlsx import apply_import, export_xlsx, read_import, summary
from .product_form import CatalogWindow, ProductForm, ask_export_path, ask_import_path, to_initial
from .tax_panel import TaxPanel
from ..engine.worker import EngineWorker
from ..platform import clipboard
from ..platform.hotkeys import HotkeyManager
from ..platform.screen import grab_monitor_under_pointer
from ..storage.history import History
from ..storage.paths import data_dir
from ..storage.settings import load_settings, save_settings
from ..storage.testset import cleanup_diagnostic, save_diagnostic, save_for_test
from .confirm_dialog import ChoiceDialog, ConfirmDialog, NotFoundDialog
from .controller import Controller, Copied, NeedChoice, NeedConfirm, NotFound, Status
from .floating import FloatingWindow
from .main_window import MainWindow
from .overlay import SelectionOverlay
from .theme import asset

log = logging.getLogger("gtin.app")
SUPPORTED = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff")
NO_IMAGE = "Nenhuma imagem copiada. No WhatsApp Web: clique direito na foto → Copiar imagem → F7."


@dataclass
class Job:
    source: str  # "F8" | "Ctrl+F8" | "F7" | "Arrastar" | "Importação"
    image: Image.Image
    mode: str  # "full" | "region"
    monitor: dict | None = None
    name: str = ""


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", compress_level=1)
    return buf.getvalue()


class GTINApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(f"GTIN Capture Pro {__version__} Oriontax")
        self.settings = load_settings()
        self.history = History()
        warnings = self.history.load()
        self.catalog = Catalog()
        warnings += self.catalog.load()
        self.last_code: str | None = None
        self.form: ProductForm | None = None
        self.controller = Controller(self.history, self.settings, self._set_clipboard, catalog=self.catalog)
        self.worker = EngineWorker()
        self.worker.start()
        self.hotkey_events: queue.Queue[str] = queue.Queue()
        self.hotkeys = HotkeyManager(self.hotkey_events)
        self.job_seq = 0
        self.jobs: dict[int, Job] = {}
        self.timeout_job = None
        self.capturing = False  # entre esconder as janelas e enviar a imagem (F8 / Ctrl+F8)
        self.batch: list[Path] = []
        self.batch_active = False
        self.last_clip_text = clipboard.get_clipboard_text()
        self.last_clip_seq = clipboard.sequence_number()
        self.diag_dir = data_dir() / "diagnostic"
        cleanup_diagnostic(self.diag_dir)

        self.logo_main = self._load_image("oriontax_logo.png", (150, 56))
        self.logo_float = self._load_image("oriontax_logo.png", (96, 34))
        try:
            root.iconbitmap(str(asset("oriontax.ico")))
        except Exception:
            pass

        self.main = MainWindow(root, self.logo_main, {
            "scan": self.scan_screen, "clipboard_image": self.read_clipboard_image, "import": self.import_images,
            "toggle_clipboard": self._toggle_clipboard, "copy_selected": self.copy_selected,
            "copy_all": self.copy_all, "remove": self.remove_selected, "clear": self.clear_list,
            "review": self.review_selected, "catalog": self.open_catalog,
        })
        self.main.clip_var.set(self.settings.clipboard_text_capture)
        self.floating = FloatingWindow(root, self.logo_float, self.scan_screen, self.read_clipboard_image,
                                       self.show_main, self.close, on_taxes=self.taxes_for_last)
        self.tax_panel = TaxPanel(root, self._copy_tax_text, self.edit_product)
        root.protocol("WM_DELETE_WINDOW", self.hide_main)
        self._enable_drop()
        self.refresh_list()

        errors = self.hotkeys.start()
        if errors:
            self.set_status("Atalhos indisponíveis: " + " ".join(errors), "warning")
        else:
            self.set_status("Atalhos ativos: F7 imagem copiada • F8 tela • Ctrl+F8 área • F9 parar.", "success")
        for w in warnings:
            self.set_status(w, "warning")
        root.withdraw()
        root.after(100, self._poll)
        root.after(500, self._poll_clipboard)

    # ---------- utilidades ----------
    def _load_image(self, name, size):
        try:
            img = Image.open(asset(name)).convert("RGBA")
            img.thumbnail(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    def _enable_drop(self):
        try:
            from tkinterdnd2 import DND_FILES

            for w in (self.root, self.floating):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            log.info("arrastar e soltar indisponível")

    def set_status(self, text: str, state: str = "normal") -> None:
        self.main.set_status(text, state)
        self.floating.set_status(text, state)

    def _set_clipboard(self, text: str) -> None:
        clipboard.set_clipboard_text(text)
        self.last_clip_text = text

    def refresh_list(self):
        self.main.render(self.history.records, has_taxes=lambda code: code in self.catalog)

    # ---------- cadastro de impostos ----------
    def _after_copy(self, action) -> None:
        """Depois de copiar um GTIN: mostra os impostos cadastrados, se houver."""
        self.last_code = action.code
        if action.product is not None:
            self.tax_panel.show(action.product)
        else:
            self.tax_panel.hide()  # nunca deixar à vista os impostos do GTIN anterior

    def _copy_tax_text(self, text: str) -> None:
        try:
            self._set_clipboard(text)
        except OSError:
            self.set_status("Impostos NÃO copiados: área de transferência ocupada. Tente de novo.", "danger")
            return
        self.set_status("Impostos copiados. Cole na conversa do cliente.", "success")

    def taxes_for_last(self) -> None:
        if not self.last_code:
            self.set_status("Leia um GTIN primeiro (F7 ou F8).", "warning")
            return
        self.open_taxes(self.last_code)

    def open_taxes(self, code: str) -> None:
        product = self.catalog.get(code)
        if product is not None:
            self.tax_panel.show(product)
        else:
            self.edit_product(None, code)

    def _panel_is_for(self, gtin: str) -> bool:
        shown = self.tax_panel.product
        return self.tax_panel.is_open() and shown is not None and normalize14(shown.gtin) == normalize14(gtin)

    def edit_product(self, product, gtin: str = "") -> None:
        if self.form is not None and self.form.winfo_exists():
            self.form.deiconify()
            self.form.lift()
            return
        form = self.form = ProductForm(self.root, to_initial(product, gtin), editing=product is not None,
                                       on_copy_gtin=lambda g: self._copy_tax_text_silent(g))
        try:
            self.root.wait_window(form)
        finally:
            self.form = None
        if form.result is None:
            return
        if form.result == "delete":
            self.catalog.delete(product.gtin)
            if self._panel_is_for(product.gtin):
                self.tax_panel.hide()
            msg = "Produto excluído do cadastro de impostos."
        else:
            if product is None and form.result.gtin in self.catalog and not messagebox.askyesno(
                    "Já cadastrado", f"O GTIN {form.result.gtin} já tem impostos cadastrados. Substituir?",
                    parent=self.root):
                return
            self.catalog.upsert(form.result, os.environ.get("USERNAME", ""))
            # Enquanto o formulário estava aberto, outra leitura pode ter acontecido (F7/F8):
            # só mostra o painel se ele ainda é do GTIN atual.
            if self.last_code is None or normalize14(self.last_code) == normalize14(form.result.gtin)                     or self._panel_is_for(form.result.gtin):
                self.tax_panel.show(form.result)
            msg = f"Impostos de {form.result.gtin} salvos."
        if not self.catalog.save():
            msg = "O cadastro de impostos NÃO foi salvo (arquivo em uso ou corrompido). Veja o aviso ao abrir o programa."
            self.set_status(msg, "danger")
        else:
            self.set_status(msg, "success")
        self.refresh_list()

    def _copy_tax_text_silent(self, text: str) -> None:
        try:
            self._set_clipboard(text)
        except OSError:
            pass

    def open_catalog(self) -> None:
        CatalogWindow(self.root, len(self.catalog.all()), lambda: self.edit_product(None),
                      self.import_catalog, self.export_catalog)

    def import_catalog(self) -> None:
        path = ask_import_path(self.root)
        if not path:
            return
        try:
            preview = read_import(Path(path), self.catalog)
        except Exception as exc:
            messagebox.showerror("Importar planilha", f"Não foi possível ler o arquivo: {exc}", parent=self.root)
            return
        text = summary(preview)
        if preview.errors:
            shown = "\n".join(preview.errors[:8]) + ("\n…" if len(preview.errors) > 8 else "")
            text += f"\n\nLinhas ignoradas:\n{shown}"
        include = False
        if preview.changed:
            include = messagebox.askyesno("Importar planilha", text + f"\n\nAtualizar os {len(preview.changed)} "
                                          "produto(s) com impostos diferentes do cadastro?", parent=self.root)
        elif not preview.new:
            messagebox.showinfo("Importar planilha", text, parent=self.root)
            return
        count = apply_import(preview, self.catalog, include, os.environ.get("USERNAME", ""))
        if self.catalog.save():
            self.set_status(f"Cadastro de impostos: {count} produto(s) importado(s). {summary(preview)}", "success")
        else:
            self.set_status("Importação NÃO salva: cadastro de impostos em uso ou corrompido.", "danger")
        self.refresh_list()

    def export_catalog(self) -> None:
        path = ask_export_path(self.root)
        if not path:
            return
        try:
            export_xlsx(self.catalog.all(), Path(path))
        except Exception as exc:
            messagebox.showerror("Exportar planilha", f"Não foi possível salvar: {exc}", parent=self.root)
            return
        self.set_status(f"Cadastro de impostos exportado: {Path(path).name}", "success")

    def show_main(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide_main(self):
        self.root.withdraw()

    # ---------- disparo de leituras ----------
    def _busy(self) -> bool:
        if self.worker.busy or self.batch_active or self.capturing:
            self.set_status("Já existe uma leitura em andamento. F9 cancela.", "warning")
            return True
        return False

    STARTUP_LIMIT_S = 90  # o motor precisa começar a ler em até 90 s (aquecimento num PC lento)

    def _submit(self, job: Job) -> None:
        self.tax_panel.hide()  # nova leitura: o painel volta só se o novo GTIN tiver impostos
        self.job_seq += 1
        self.jobs[self.job_seq] = job
        self.worker.submit(self.job_seq, _png(job.image), job.mode)
        if job.source != "Importação":
            self.set_status("Analisando imagem... F9 para cancelar.", "reading")
        self._clear_timeout()
        self._submitted_at = time.monotonic()
        self.timeout_job = self.root.after(250, self._watch_timeout)

    def _clear_timeout(self):
        if self.timeout_job is not None:
            self.root.after_cancel(self.timeout_job)
            self.timeout_job = None

    def _watch_timeout(self):
        """O tempo limite conta a partir do início real da leitura (não do aquecimento do motor)."""
        self.timeout_job = None
        if not self.worker.busy:
            return
        running = self.worker.running_for()
        waited = time.monotonic() - self._submitted_at
        if (running is not None and running >= self.settings.timeout_s) or (running is None and waited >= self.STARTUP_LIMIT_S):
            self.worker.cancel("timeout")
            return
        self.timeout_job = self.root.after(250, self._watch_timeout)

    def _hide_windows(self):
        was_main = self.root.state() != "withdrawn"
        self.floating.withdraw()
        self.root.withdraw()
        self.tax_panel.hide()
        if self.form is not None and self.form.winfo_exists():
            self.form.withdraw()
        return was_main

    def _show_windows(self, was_main):
        self.floating.deiconify()
        self.floating.lift()
        if was_main:
            self.root.deiconify()
        if self.form is not None and self.form.winfo_exists():
            self.form.deiconify()
            self.form.lift()

    def scan_screen(self):
        if self._busy():
            return
        self.capturing = True
        was_main = self._hide_windows()

        def capture():
            try:
                img, mon = grab_monitor_under_pointer()
            except Exception as exc:
                log.exception("falha na captura de tela")
                self.set_status(f"Não foi possível capturar a tela: {exc}", "danger")
                return
            finally:
                self.capturing = False
                self._show_windows(was_main)
            self._submit(Job("F8", img, "full", mon))

        self.root.after(150, self._guard(capture))

    def scan_region(self, image: Image.Image | None = None, monitor: dict | None = None):
        if self._busy():
            return
        self.capturing = True
        was_main = self._hide_windows()

        def select(img, mon):
            try:
                ov = SelectionOverlay(self.root, img, mon)
                self.root.wait_window(ov)
            finally:
                self.capturing = False
                self._show_windows(was_main)
            if not ov.result:
                self.set_status("Seleção cancelada.", "normal")
                return
            self._submit(Job("Ctrl+F8", img.crop(ov.result), "region", mon))

        if image is not None:
            self.root.after(50, self._guard(lambda: select(image, monitor)))
            return

        def capture():
            try:
                img, mon = grab_monitor_under_pointer()
            except Exception as exc:
                self.capturing = False
                self._show_windows(was_main)
                self.set_status(f"Não foi possível capturar a tela: {exc}", "danger")
                return
            select(img, mon)

        self.root.after(150, self._guard(capture))

    def read_clipboard_image(self):
        if self._busy():
            return
        try:
            img = clipboard.get_clipboard_image()
        except ImageTooLarge:
            self.set_status("A imagem copiada é grande demais para abrir. Reduza a imagem e tente de novo.", "danger")
            return
        if img is None:
            self.set_status(NO_IMAGE, "warning")
            return
        self._submit(Job("F7", img, "full"))

    def _on_drop(self, event):
        paths = [Path(p) for p in self.root.tk.splitlist(event.data)]
        paths = [p for p in paths if p.suffix.lower() in SUPPORTED and p.is_file()]
        if not paths:
            self.set_status("Solte arquivos de imagem (png, jpg, webp, bmp, tif).", "warning")
            return
        if len(paths) == 1:
            if self._busy():
                return
            try:
                img = load_image(paths[0])
            except ImageTooLarge:
                self.set_status(f"{paths[0].name} é grande demais para abrir. Reduza a imagem e tente de novo.", "danger")
                return
            except Exception:
                self.set_status(f"Não foi possível abrir {paths[0].name}.", "danger")
                return
            self._submit(Job("Arrastar", img, "full", name=paths[0].name))
        else:
            self._start_batch(paths)

    def import_images(self):
        names = filedialog.askopenfilenames(title="Importar imagens",
                                            filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff")])
        if names:
            self._start_batch([Path(n) for n in names])

    def _start_batch(self, paths):
        if self._busy():
            return
        self.batch = list(paths)
        self.batch_total = len(paths)
        self.batch_active = True
        self.controller.start_batch()
        self._next_batch()

    def _next_batch(self):
        while self.batch:
            p = self.batch.pop(0)
            done = self.batch_total - len(self.batch)
            self.set_status(f"Analisando {done}/{self.batch_total}: {p.name}... F9 para parar.", "reading")
            try:
                img = load_image(p)
            except Exception:
                self.controller.on_batch_result(p.name, _not_read())
                continue
            self._submit(Job("Importação", img, "full", name=p.name))
            return
        self.batch_active = False
        s = self.controller.batch_summary()
        self.refresh_list()
        self.set_status(s.text, s.state)

    def cancel(self):
        if self.batch_active:
            current = [j.name for j in self.jobs.values() if j.source == "Importação"]
            self.controller.cancel_batch(current + [p.name for p in self.batch])
            self.batch.clear()
        if self.worker.busy:
            self.worker.cancel("cancelled")
        elif not self.batch_active:
            self.set_status("Nenhuma leitura em andamento.", "normal")

    # ---------- resultados ----------
    def _guard(self, fn):
        """Embrulha callbacks do Tk: um erro vira status + log, nunca derruba o laço de eventos."""
        def wrapper(*a, **k):
            try:
                return fn(*a, **k)
            except Exception as exc:  # noqa: BLE001
                log.exception("erro em %s", getattr(fn, "__name__", fn))
                self.set_status(f"Erro inesperado: {exc}. Detalhes no log.", "danger")
        return wrapper

    def _poll(self):
        try:
            self._poll_once()
        except Exception as exc:  # noqa: BLE001 - o laço nunca pode parar
            log.exception("erro no laço de eventos")
            self.set_status(f"Erro inesperado: {exc}. Detalhes no log.", "danger")
        finally:
            self.root.after(100, self._poll)

    def _poll_once(self):
        handlers = {"scan_screen": self.scan_screen, "scan_region": self.scan_region,
                    "cancel": self.cancel, "clipboard_image": self.read_clipboard_image}
        while True:
            try:
                ev = self.hotkey_events.get_nowait()
            except queue.Empty:
                break
            self._guard(handlers[ev])()
        got = self.worker.poll()
        if got:
            job_id, result = got
            job = self.jobs.pop(job_id, None)
            if job is not None:
                if job.source == "Importação":
                    if result.status == "cancelled":
                        self.batch.clear()
                    else:
                        self.controller.on_batch_result(job.name, result)
                    self._next_batch()
                else:
                    self._clear_timeout()
                    self._handle(job, result)

    def _handle(self, job: Job, result):
        action = self.controller.on_result(job.source, result)
        if isinstance(action, Copied):
            self.refresh_list()
            self.set_status(action.text, "success")
            self._after_copy(action)
        elif isinstance(action, Status):
            self.set_status(action.text, action.state)
        elif isinstance(action, NeedConfirm):
            self.set_status("Confira o GTIN lido.", "warning")
            self._confirm(action.read.code, action.read.crop_png, action.read.method, job)
        elif isinstance(action, NeedChoice):
            dlg = ChoiceDialog(self.root, action.reads)
            self.root.wait_window(dlg)
            if dlg.result:
                self._apply(self.controller.confirm(dlg.result, job.source))
            else:
                self.set_status("Nenhum GTIN escolhido.", "normal")
        elif isinstance(action, NotFound):
            self.set_status("GTIN não identificado.", "warning")
            if self.settings.diagnostic_mode and job.mode == "region":
                save_diagnostic(self.diag_dir, job.image)
            dlg = NotFoundDialog(self.root, action.hint, can_select=job.source in ("F8", "Ctrl+F8"))
            self.root.wait_window(dlg)
            if dlg.result == "select":
                self.scan_region(job.image if job.source == "F8" else None, job.monitor)
            elif dlg.result == "save_test":
                self._save_test(job.image, "")

    def _confirm(self, code, crop_png, method, job):
        dlg = ConfirmDialog(self.root, code, crop_png, method)
        self.root.wait_window(dlg)
        if not dlg.result:
            self.set_status("Leitura descartada.", "normal")
            return
        kind, value = dlg.result
        if kind == "confirm":
            self._apply(self.controller.confirm(value, job.source))
        else:
            self._save_test(job.image, value if is_valid_gtin(value) else "")

    def _apply(self, action):
        if isinstance(action, Copied):
            self.refresh_list()
            self.set_status(action.text, "success")
            self._after_copy(action)
        elif isinstance(action, Status):
            self.set_status(action.text, action.state)

    def _save_test(self, image, code):
        folder = self.settings.test_save_dir
        if not folder:
            folder = filedialog.askdirectory(title="Pasta para fotos de teste (fora do projeto)")
            if not folder:
                return
            self.settings.test_save_dir = folder
            save_settings(self.settings)
        if not code:
            code = simpledialog.askstring("GTIN correto", "Digite o GTIN correto (deixe vazio se não houver código):",
                                          parent=self.root) or ""
            code = code.strip()
            if code and not is_valid_gtin(code):
                messagebox.showwarning("GTIN inválido", "O dígito verificador não confere. Nada foi salvo.")
                return
        path = save_for_test(Path(folder), image, code)
        self.set_status(f"Imagem salva para teste: {path.name}", "success")

    # ---------- lista ----------
    def review_selected(self):
        idx = self.main.selected_indices()
        if len(idx) != 1:
            return
        rec = self.history.records[idx[0]]
        if rec.confidence != "conferir":
            self.last_code = rec.code
            self.open_taxes(rec.code)
            return
        crop = self.controller.review_crop(rec.code)
        dlg = ConfirmDialog(self.root, rec.code, crop, "ocr" if crop else "barcode")
        self.root.wait_window(dlg)
        if dlg.result and dlg.result[0] == "confirm":
            self._apply(self.controller.review(rec.code, dlg.result[1]))
            self.refresh_list()

    def _copy_codes(self, codes, extra=""):
        try:
            self._set_clipboard("\r\n".join(codes))
        except OSError:
            self.set_status("NÃO copiado: área de transferência ocupada. Tente de novo.", "danger")
            return
        self.set_status(f"{len(codes)} GTIN(s) copiado(s).{extra}", "warning" if extra else "success")

    def copy_selected(self):
        recs = [self.history.records[i] for i in self.main.selected_indices()]
        pending = sum(r.confidence == "conferir" for r in recs)
        if recs:
            self._copy_codes([r.code for r in recs],
                             f" Atenção: {pending} ainda a conferir." if pending else "")

    def copy_all(self):
        codes, skipped = self.controller.copy_all_codes()
        if codes:
            self._copy_codes(codes, f" {skipped} item(ns) ⚠ a conferir ficaram de fora." if skipped else "")
        elif skipped:
            self.set_status("Todos os itens estão ⚠ a conferir: dê duplo clique para conferir.", "warning")

    def _save_history(self) -> bool:
        if self.history.save():
            return True
        self.set_status("Não foi possível salvar o histórico (arquivo em uso?). A lista continua aberta; "
                        "nova tentativa no próximo salvamento.", "danger")
        return False

    def remove_selected(self):
        idx = self.main.selected_indices()
        if not idx:
            return
        self.history.remove([self.history.records[i].code for i in idx])
        self._save_history()
        self.refresh_list()

    def clear_list(self):
        if self.history.records and messagebox.askyesno("Limpar lista", "Deseja apagar todos os GTINs?", parent=self.root):
            self.history.clear()
            if self._save_history():
                self.set_status("Lista limpa.", "normal")
            self.refresh_list()

    def _toggle_clipboard(self, value: bool):
        self.settings.clipboard_text_capture = value
        save_settings(self.settings)

    def _poll_clipboard(self):
        try:
            seq = clipboard.sequence_number()
            if seq == self.last_clip_seq:
                return  # nada novo: não abre a área de transferência (não atrapalha outros programas)
            self.last_clip_seq = seq
            text = clipboard.get_clipboard_text() if self.settings.clipboard_text_capture else None
            if text is not None and text != self.last_clip_text:
                self.last_clip_text = text
                status = self.controller.on_clipboard_text(text)
                if status:
                    self.tax_panel.hide()
                    self.refresh_list()
                    self.set_status(status.text, status.state)
        except Exception:
            log.exception("falha ao ler a área de transferência")
        finally:
            self.root.after(500, self._poll_clipboard)

    def close(self):
        if not messagebox.askyesno("Fechar", "Fechar o GTIN Capture? Os atalhos F7/F8/F9 deixam de funcionar.", parent=self.floating):
            return
        while not self.history.save() and self.history.records:
            if self.history.save_disabled:
                if not messagebox.askyesno("Histórico não salvo",
                                           "O histórico não pôde ser lido ao abrir, então a lista desta sessão não "
                                           "será salva. Copie o que precisar antes. Fechar mesmo assim?",
                                           parent=self.floating):
                    return
                break
            if not messagebox.askretrycancel("Histórico não salvo",
                                             "Não foi possível salvar o histórico (arquivo em uso?). Tentar de novo?",
                                             parent=self.floating):
                return
        self.hotkeys.stop()
        self.worker.stop()
        self.root.destroy()


def _not_read():
    from ..engine.types import ScanResult
    return ScanResult("not_found", [])

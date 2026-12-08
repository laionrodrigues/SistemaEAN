"""Painel com os impostos cadastrados do GTIN lido (uma janela só, reaproveitada a cada leitura)."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..storage.catalog import Product
from .tax_text import format_taxes
from .theme import COLORS, FONT, FONT_BOLD, button

BG = COLORS["panel"]


class TaxPanel:
    def __init__(self, master, on_copy: Callable[[str], None], on_edit: Callable[[Product], None]):
        self.master = master
        self.on_copy = on_copy
        self.on_edit = on_edit
        self.win: tk.Toplevel | None = None
        self.product: Product | None = None

    def _build(self) -> None:
        self.win = tk.Toplevel(self.master)
        self.win.title("Impostos cadastrados")
        self.win.configure(bg=BG)
        self.win.attributes("-topmost", True)
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.hide)
        self.win.bind("<Escape>", lambda e: self.hide())
        self.title = tk.Label(self.win, text="", bg=BG, fg=COLORS["text"], font=FONT_BOLD, anchor="w")
        self.title.pack(fill="x", padx=14, pady=(12, 4))
        self.text = tk.Text(self.win, width=62, height=7, wrap="word", bg=COLORS["list_bg"], fg="#d5e0ef",
                            font=("Consolas", 10), relief="flat", padx=8, pady=8)
        self.text.pack(padx=14, pady=4)
        self.meta = tk.Label(self.win, text="", bg=BG, fg=COLORS["muted"], font=("Segoe UI", 8), anchor="w")
        self.meta.pack(fill="x", padx=14)
        row = tk.Frame(self.win, bg=BG)
        row.pack(fill="x", padx=14, pady=(6, 12))
        button(row, "Copiar impostos", self._copy, primary=True).pack(side="right")
        button(row, "Fechar", self.hide).pack(side="right", padx=6)
        button(row, "Editar", lambda: self.product and self.on_edit(self.product)).pack(side="left")

    def show(self, product: Product) -> None:
        """Mostra (ou atualiza) o painel para este produto; não empilha janelas."""
        if self.win is None or not self.win.winfo_exists():
            self._build()
        self.product = product
        self.title.configure(text=f"{product.descricao}  ·  {product.gtin}")
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", format_taxes(product))
        lines = int(self.text.index("end-1c").split(".")[0])
        self.text.configure(height=max(4, min(10, lines)), state="disabled")
        quem = f"Cadastrado por {product.cadastrado_por}" if product.cadastrado_por else "Cadastrado"
        self.meta.configure(text=f"{quem} em {product.atualizado_em.replace('T', ' ')[:16]}" if product.atualizado_em else "")
        self.win.deiconify()
        self.win.lift()
        self._place()

    def _place(self) -> None:
        self.win.update_idletasks()
        try:
            from ..platform.screen import place_dialog, work_area_at
            px, py = self.win.winfo_pointerx(), self.win.winfo_pointery()
            x, y = place_dialog(work_area_at(px, py), (px + 40, py), (self.win.winfo_width(), self.win.winfo_height()))
            self.win.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _copy(self) -> None:
        if self.product:
            # CRLF: o sistema de destino e o Bloco de Notas juntam linhas separadas só por \n
            self.on_copy(format_taxes(self.product).replace("\n", "\r\n"))

    def hide(self) -> None:
        if self.win is not None and self.win.winfo_exists():
            self.win.withdraw()

    def is_open(self) -> bool:
        return bool(self.win is not None and self.win.winfo_exists() and self.win.state() != "withdrawn")

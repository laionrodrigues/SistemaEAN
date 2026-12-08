"""Janela flutuante sempre no topo."""
from __future__ import annotations

import tkinter as tk

from .theme import COLORS, FONT, FONT_BOLD, STATE_COLORS, button

BG = "#0b1421"


class FloatingWindow(tk.Toplevel):
    def __init__(self, master, logo, on_scan, on_clipboard_image, on_list, on_close, on_taxes=None):
        super().__init__(master)
        self.title("Oriontax - GTIN")
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.configure(bg=BG)
        self.geometry("300x212+20+180")
        self.protocol("WM_DELETE_WINDOW", on_close)

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=10, pady=(8, 4))
        if logo is not None:
            tk.Label(top, image=logo, bg=BG).pack(side="left")
        else:
            tk.Label(top, text="ORIONTAX", fg="#93a6bf", bg=BG, font=FONT_BOLD).pack(side="left")
        button(top, "Lista", on_list).pack(side="right")

        button(self, "▥  LER DA TELA   F8", on_scan, primary=True).pack(fill="x", padx=10, pady=(4, 2))
        button(self, "⧉  LER IMAGEM COPIADA   F7", on_clipboard_image).pack(fill="x", padx=10, pady=2)
        if on_taxes is not None:
            button(self, "$  IMPOSTOS DO ÚLTIMO GTIN", on_taxes).pack(fill="x", padx=10, pady=2)

        self.status = tk.Label(self, text="Pronto", fg=STATE_COLORS["normal"], bg=BG, font=FONT,
                               anchor="w", wraplength=280, justify="left")
        self.status.pack(fill="x", padx=10, pady=(4, 0))
        tk.Label(self, text="F8 tela  •  Ctrl+F8 área  •  F9 parar", fg="#61748f", bg=BG,
                 font=("Segoe UI", 8)).pack(fill="x", padx=10, pady=(0, 6))

    def set_status(self, text: str, state: str) -> None:
        self.status.configure(text=text, fg=STATE_COLORS.get(state, COLORS["muted"]))

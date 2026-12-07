"""Diálogos: confirmar leitura duvidosa, escolher entre vários, falha de leitura."""
from __future__ import annotations

import io
import tkinter as tk

from PIL import Image, ImageTk

from ..engine.gtin import is_valid_gtin
from .theme import COLORS, FONT, FONT_MONO, button

BG = COLORS["panel"]


def _photo(png: bytes, max_w=520, max_h=260):
    if not png:
        return None
    img = Image.open(io.BytesIO(png)).convert("RGB")
    f = min(max_w / img.width, max_h / img.height, 3.0)
    img = img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(img)


class _Dialog(tk.Toplevel):
    def __init__(self, master, title):
        super().__init__(master)
        self.title(title)
        self.configure(bg=BG)
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.result = None
        self.bind("<Escape>", lambda e: self.destroy())

    def center(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        px, py = self.winfo_pointerx(), self.winfo_pointery()
        try:
            from ..platform.screen import place_dialog, work_area_at
            x, y = place_dialog(work_area_at(px, py), (px, py), (w, h))
        except Exception:
            x, y = max(0, px - w // 2), max(0, py - h // 2)
        self.geometry(f"+{x}+{y}")
        self.grab_set()
        self.focus_force()


class ConfirmDialog(_Dialog):
    """result = ("confirm", código) | ("save_test", código) | None."""

    def __init__(self, master, code: str, crop_png: bytes, method: str):
        super().__init__(master, "Confirmar GTIN")
        why = "lido pelos números impressos" if method == "ocr" else "leitura das barras com pouca certeza"
        tk.Label(self, text=f"Confira o código ({why}):", bg=BG, fg=COLORS["text"], font=FONT).pack(padx=16, pady=(14, 6), anchor="w")
        self.photo = _photo(crop_png)
        if self.photo:
            tk.Label(self, image=self.photo, bg="white").pack(padx=16, pady=4)
        self.var = tk.StringVar(value=code)
        self.entry = tk.Entry(self, textvariable=self.var, font=("Consolas", 18), justify="center",
                              bg=COLORS["list_bg"], fg="white", insertbackground="white", relief="flat")
        self.entry.pack(fill="x", padx=16, pady=8, ipady=4)
        self.hint = tk.Label(self, text="", bg=BG, fg=COLORS["danger"], font=FONT)
        self.hint.pack()
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=16, pady=(4, 14))
        self.ok = button(row, "Confirmar e copiar", self._confirm, primary=True)
        self.ok.pack(side="right")
        button(row, "Descartar", self.destroy).pack(side="right", padx=6)
        button(row, "Salvar para teste", self._save).pack(side="left")
        self.var.trace_add("write", lambda *a: self._validate())
        self.entry.bind("<Return>", lambda e: self._confirm())
        self._validate()
        self.center()
        self.entry.focus_set()

    def _validate(self):
        ok = is_valid_gtin(self.var.get().strip())
        self.ok.configure(state="normal" if ok else "disabled")
        self.hint.configure(text="" if ok else "Dígito verificador não confere.")

    def _confirm(self):
        if is_valid_gtin(self.var.get().strip()):
            self.result = ("confirm", self.var.get().strip())
            self.destroy()

    def _save(self):
        self.result = ("save_test", self.var.get().strip())
        self.destroy()


class ChoiceDialog(_Dialog):
    """Vários GTINs na mesma imagem. result = código escolhido | None."""

    def __init__(self, master, reads):
        super().__init__(master, "Mais de um GTIN encontrado")
        tk.Label(self, text="Encontrei mais de um código. Qual deles?", bg=BG, fg=COLORS["text"], font=FONT).pack(padx=16, pady=(14, 6), anchor="w")
        self.photos = []
        for r in reads[:4]:
            row = tk.Frame(self, bg=COLORS["panel2"])
            row.pack(fill="x", padx=16, pady=4)
            ph = _photo(r.crop_png, 260, 110)
            self.photos.append(ph)
            if ph:
                tk.Label(row, image=ph, bg="white").pack(side="left", padx=6, pady=6)
            tk.Label(row, text=r.code, bg=COLORS["panel2"], fg="white", font=FONT_MONO).pack(side="left", padx=10)
            button(row, "Usar este", lambda c=r.code: self._pick(c), primary=True).pack(side="right", padx=8)
        button(self, "Cancelar", self.destroy).pack(pady=(6, 14))
        self.center()

    def _pick(self, code):
        self.result = code
        self.destroy()


class NotFoundDialog(_Dialog):
    """result = "select" | "save_test" | None."""

    def __init__(self, master, hint: str, can_select: bool):
        super().__init__(master, "GTIN não identificado")
        tk.Label(self, text=hint, bg=BG, fg=COLORS["text"], font=FONT, wraplength=420, justify="left").pack(padx=16, pady=(16, 10))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=16, pady=(0, 14))
        if can_select:
            button(row, "Selecionar a área do código", lambda: self._set("select"), primary=True).pack(side="right")
        button(row, "Fechar", self.destroy).pack(side="right", padx=6)
        button(row, "Salvar para teste", lambda: self._set("save_test")).pack(side="left")
        self.center()

    def _set(self, value):
        self.result = value
        self.destroy()

"""Seletor de área sobre a tela congelada (Ctrl+F8)."""
from __future__ import annotations

import tkinter as tk

from PIL import Image, ImageEnhance, ImageTk

from .theme import COLORS


class SelectionOverlay(tk.Toplevel):
    """Mostra o print do monitor e devolve a área escolhida em coordenadas da imagem."""

    def __init__(self, master, image: Image.Image, monitor: dict):
        super().__init__(master)
        self.result: tuple[int, int, int, int] | None = None
        self.image = image
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.geometry(f"{monitor['width']}x{monitor['height']}+{monitor['left']}+{monitor['top']}")
        self.sx = image.width / monitor["width"]
        self.sy = image.height / monitor["height"]

        shown = image.resize((monitor["width"], monitor["height"])) if self.sx != 1 or self.sy != 1 else image
        self.photo = ImageTk.PhotoImage(ImageEnhance.Brightness(shown).enhance(0.75))
        self.canvas = tk.Canvas(self, highlightthickness=0, cursor="cross")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.canvas.create_rectangle(0, 0, monitor["width"], 38, fill="black", stipple="gray50", outline="")
        self.canvas.create_text(monitor["width"] // 2, 19, text="Selecione o código de barras (com os números) • ESC cancela",
                                fill="white", font=("Segoe UI Semibold", 12))
        self.start = None
        self.rect = None
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.bind("<Escape>", lambda e: self.destroy())
        self.focus_force()
        self.grab_set()

    def _press(self, e):
        self.start = (e.x, e.y)
        if self.rect:
            self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(e.x, e.y, e.x, e.y, outline=COLORS["accent"], width=3)

    def _drag(self, e):
        if self.start and self.rect:
            self.canvas.coords(self.rect, *self.start, e.x, e.y)

    def _release(self, e):
        if not self.start:
            return
        x1, x2 = sorted((self.start[0], e.x))
        y1, y2 = sorted((self.start[1], e.y))
        if x2 - x1 >= 12 and y2 - y1 >= 8:
            self.result = (int(x1 * self.sx), int(y1 * self.sy), int(x2 * self.sx), int(y2 * self.sy))
        self.destroy()

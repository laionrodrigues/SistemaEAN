"""Identidade visual (cores da 9.7) e utilidades de widgets."""
from __future__ import annotations

import sys
from pathlib import Path

COLORS = {
    "bg": "#07101d",
    "panel": "#0d1726",
    "panel2": "#101d2f",
    "border": "#1f3047",
    "text": "#f4f7fb",
    "muted": "#8ea1b9",
    "accent": "#2f6df6",
    "accent_hover": "#245dd8",
    "success": "#26c281",
    "warning": "#f0a83c",
    "danger": "#ef6472",
    "list_bg": "#08111e",
    "selection": "#173f80",
}
STATE_COLORS = {
    "normal": "#bac8db",
    "reading": "#9ec0ff",
    "success": COLORS["success"],
    "warning": COLORS["warning"],
    "danger": COLORS["danger"],
}
FONT = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI Semibold", 10)
FONT_TITLE = ("Segoe UI Semibold", 15)
FONT_MONO = ("Consolas", 12)


def asset(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    p = base / "gtin_capture" / "assets" / name
    return p if p.exists() else Path(__file__).resolve().parents[1] / "assets" / name


def button(master, text, command, primary=False, **kw):
    import tkinter as tk

    bg = COLORS["accent"] if primary else "#142238"
    hover = COLORS["accent_hover"] if primary else "#1b2e4b"
    b = tk.Button(master, text=text, command=command, bg=bg, fg="white" if primary else "#c8d6e8",
                  activebackground=hover, activeforeground="white", relief="flat", bd=0,
                  cursor="hand2", font=FONT_BOLD if primary else FONT, padx=12, pady=6, **kw)
    b.bind("<Enter>", lambda e: b.configure(bg=hover))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    return b

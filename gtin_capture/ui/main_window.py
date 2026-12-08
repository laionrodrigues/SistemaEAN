"""Janela principal: lista de GTINs."""
from __future__ import annotations

import tkinter as tk

from .. import __version__
from .theme import COLORS, FONT, FONT_MONO, FONT_TITLE, STATE_COLORS, button

SOURCE_LABEL = {"high": "", "medium": "", "conferir": "   ⚠ conferir"}


class MainWindow:
    def __init__(self, root: tk.Tk, logo, actions: dict):
        self.root = root
        c = COLORS
        root.configure(bg=c["bg"])
        root.geometry("900x620")
        root.minsize(720, 480)

        header = tk.Frame(root, bg=c["bg"])
        header.pack(fill="x", padx=20, pady=(16, 8))
        if logo is not None:
            tk.Label(header, image=logo, bg=c["bg"]).pack(side="left", padx=(0, 14))
        titles = tk.Frame(header, bg=c["bg"])
        titles.pack(side="left")
        tk.Label(titles, text="Coletor de GTIN", fg=c["text"], bg=c["bg"], font=FONT_TITLE).pack(anchor="w")
        tk.Label(titles, text="Leitura de GTIN por tela, imagem copiada, arquivo ou Ctrl+C",
                 fg=c["muted"], bg=c["bg"], font=FONT).pack(anchor="w")
        tk.Label(header, text=f"Oriontax • v{__version__}", fg="#9ec0ff", bg=c["panel2"], font=FONT,
                 padx=10, pady=4).pack(side="right")

        bar = tk.Frame(root, bg=c["panel"], highlightbackground=c["border"], highlightthickness=1)
        bar.pack(fill="x", padx=20, pady=4)
        button(bar, "▥  Ler GTIN da tela (F8)", actions["scan"], primary=True).pack(side="left", padx=8, pady=8)
        button(bar, "⧉  Ler imagem copiada (F7)", actions["clipboard_image"]).pack(side="left", padx=4, pady=8)
        button(bar, "＋  Importar imagens", actions["import"]).pack(side="left", padx=4, pady=8)
        if "catalog" in actions:
            button(bar, "$  Cadastro de impostos", actions["catalog"]).pack(side="left", padx=4, pady=8)
        self.clip_var = tk.BooleanVar(value=True)
        tk.Checkbutton(bar, text="Capturar GTIN ao copiar com Ctrl+C", variable=self.clip_var,
                       command=lambda: actions["toggle_clipboard"](self.clip_var.get()),
                       bg=c["panel"], fg="#c6d3e4", selectcolor="#0a1421", activebackground=c["panel"],
                       activeforeground="white", font=FONT).pack(side="right", padx=10)

        status = tk.Frame(root, bg="#0a1421")
        status.pack(fill="x", padx=20, pady=4)
        self.status = tk.Label(status, text="Pronto para capturar.", fg=STATE_COLORS["normal"], bg="#0a1421",
                               font=FONT, anchor="w", padx=10, pady=6)
        self.status.pack(side="left", fill="x", expand=True)
        self.count = tk.Label(status, text="0 GTINs", fg="#d4e3ff", bg="#15223a", font=FONT, padx=10, pady=4)
        self.count.pack(side="right", padx=6)

        panel = tk.Frame(root, bg=c["panel"], highlightbackground=c["border"], highlightthickness=1)
        panel.pack(fill="both", expand=True, padx=20, pady=(4, 8))
        top = tk.Frame(panel, bg=c["panel"])
        top.pack(fill="x", padx=10, pady=8)
        tk.Label(top, text="GTINs capturados", fg=c["text"], bg=c["panel"], font=("Segoe UI Semibold", 11)).pack(side="left")
        for label, key in (("Limpar lista", "clear"), ("Remover", "remove"), ("Copiar todos", "copy_all"),
                           ("Copiar selecionados", "copy_selected")):
            button(top, label, actions[key]).pack(side="right", padx=3)

        body = tk.Frame(panel, bg=c["panel"])
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.listbox = tk.Listbox(body, selectmode=tk.EXTENDED, bg=c["list_bg"], fg="#d5e0ef", font=FONT_MONO,
                                  selectbackground=c["selection"], selectforeground="white", relief="flat",
                                  highlightthickness=0, activestyle="none")
        sb = tk.Scrollbar(body, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.listbox.bind("<Delete>", lambda e: (actions["remove"](), "break")[1])
        self.listbox.bind("<Double-Button-1>", lambda e: actions["review"]())

        tk.Label(root, text="Dica: no WhatsApp Web, clique direito na foto → Copiar imagem → F7 lê a foto na resolução original.",
                 fg="#70839e", bg=c["bg"], font=("Segoe UI", 9)).pack(fill="x", padx=20, pady=(0, 10))

    def render(self, records, has_taxes=lambda code: False) -> None:
        self.listbox.delete(0, tk.END)
        for r in records:
            mark = "💲" if has_taxes(r.code) else "  "
            self.listbox.insert(tk.END, f"{mark} {r.code:<16}{r.source:<12}{SOURCE_LABEL.get(r.confidence, '')}")
        n = len(records)
        self.count.configure(text=f"{n} GTIN" if n == 1 else f"{n} GTINs")
        if n:
            self.listbox.see(tk.END)

    def selected_indices(self) -> list[int]:
        return list(self.listbox.curselection())

    def set_status(self, text: str, state: str) -> None:
        self.status.configure(text=text, fg=STATE_COLORS.get(state, COLORS["muted"]))

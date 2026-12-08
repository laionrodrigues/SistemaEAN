"""Formulário para cadastrar/editar os impostos de um produto e janela de importar/exportar."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

from ..storage.catalog import FIELDS, LABELS, Product, validate
from .theme import COLORS, FONT, FONT_BOLD, button

BG = COLORS["panel"]
SVRS_URL = "https://dfe-portal.svrs.rs.gov.br/Nfe/Gtin"
GROUPS = [
    ("Produto", ("gtin", "descricao", "ncm", "cest")),
    ("ICMS", ("cfop", "icms_cst", "icms_aliquota", "percentual_redbc", "icms_aliquota_reduzida", "cbenef")),
    ("PIS / COFINS", ("pis_cst", "pis_aliquota", "cofins_cst", "cofins_aliquota", "natureza_receita")),
    ("IBS / CBS", ("cst_ibs_cbs", "c_class_trib")),
    ("", ("observacao",)),
]
assert sorted(f for _, fs in GROUPS for f in fs) == sorted(FIELDS)


class ProductForm(tk.Toplevel):
    """result = Product validado | "delete" | None."""

    def __init__(self, master, initial: dict, editing: bool, on_copy_gtin=None):
        super().__init__(master)
        self.title("Editar impostos" if editing else "Cadastrar impostos")
        self.configure(bg=BG)
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.result = None
        self.vars: dict[str, tk.StringVar] = {}
        body = tk.Frame(self, bg=BG)
        body.pack(padx=14, pady=10)
        row = 0
        for title, names in GROUPS:
            if title:
                tk.Label(body, text=title, bg=BG, fg="#9ec0ff", font=FONT_BOLD).grid(row=row, column=0, sticky="w", pady=(8, 2))
                row += 1
            for i, name in enumerate(names):
                r, c = row + i // 2, (i % 2) * 2
                label = LABELS[name]
                tk.Label(body, text=label if label[1:2].isupper() else label[0].upper() + label[1:], bg=BG, fg=COLORS["muted"], font=FONT
                         ).grid(row=r, column=c, sticky="e", padx=(8, 4), pady=2)
                var = tk.StringVar(value=str(initial.get(name, "")))
                width = 46 if name in ("descricao", "observacao") else 18
                e = tk.Entry(body, textvariable=var, width=width, bg=COLORS["list_bg"], fg="white",
                             insertbackground="white", relief="flat")
                e.grid(row=r, column=c + 1, sticky="w", pady=2, columnspan=3 if width > 18 else 1)
                if name == "gtin" and editing:
                    e.configure(state="disabled", disabledbackground=COLORS["panel2"], disabledforeground="#c8d6e8")
                self.vars[name] = var
            row += (len(names) + 1) // 2
        self.errors = tk.Label(self, text="", bg=BG, fg=COLORS["danger"], font=FONT, justify="left", wraplength=560)
        self.errors.pack(fill="x", padx=14)
        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x", padx=14, pady=(4, 12))
        button(actions, "Salvar", self._save, primary=True).pack(side="right")
        button(actions, "Cancelar", self.destroy).pack(side="right", padx=6)
        if editing:
            button(actions, "Excluir do cadastro", self._delete).pack(side="left")
        else:
            def portal():
                if on_copy_gtin:
                    on_copy_gtin(self.vars["gtin"].get())
                webbrowser.open(SVRS_URL)
            button(actions, "Consultar NCM no portal (GTIN copiado)", portal).pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self._save())
        self.update_idletasks()
        self.grab_set()
        self.focus_force()

    def _save(self):
        product, errors = validate({k: v.get() for k, v in self.vars.items()})
        if errors:
            self.errors.configure(text="\n".join(errors))
            return
        self.result = product
        self.destroy()

    def _delete(self):
        if messagebox.askyesno("Excluir", "Excluir este produto do cadastro de impostos?", parent=self):
            self.result = "delete"
            self.destroy()


class CatalogWindow(tk.Toplevel):
    """Cadastro de impostos: quantidade de produtos, novo, importar e exportar planilha."""

    def __init__(self, master, count: int, on_new, on_import, on_export):
        super().__init__(master)
        self.title("Cadastro de impostos")
        self.configure(bg=BG)
        self.resizable(False, False)
        tk.Label(self, text=f"{count} produto(s) com impostos cadastrados neste computador.", bg=BG,
                 fg=COLORS["text"], font=FONT).pack(padx=16, pady=(14, 8))
        row = tk.Frame(self, bg=BG)
        row.pack(padx=16, pady=(0, 14))
        for text, fn in (("Novo produto", on_new), ("Importar planilha/JSON…", on_import), ("Exportar planilha…", on_export)):
            button(row, text, lambda f=fn: (self.destroy(), f())).pack(side="left", padx=4)
        self.bind("<Escape>", lambda e: self.destroy())


def ask_import_path(parent) -> str:
    return filedialog.askopenfilename(parent=parent, title="Importar cadastro de impostos",
                                      filetypes=[("Planilha Excel ou JSON", "*.xlsx *.json"),
                                                 ("Planilha Excel", "*.xlsx"), ("JSON", "*.json")])


def ask_export_path(parent) -> str:
    return filedialog.asksaveasfilename(parent=parent, title="Exportar cadastro de impostos",
                                        defaultextension=".xlsx", initialfile="cadastro-impostos.xlsx",
                                        filetypes=[("Planilha Excel", "*.xlsx")])


def to_initial(product: Product | None, gtin: str = "") -> dict:
    if product is None:
        return {"gtin": gtin}
    return {f: getattr(product, f) for f in FIELDS}

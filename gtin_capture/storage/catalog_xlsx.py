"""Importar e exportar o cadastro de impostos em planilha Excel (.xlsx)."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

from ..engine.gtin import normalize14
from .catalog import _DIGITS, _RATES, FIELDS, LABELS, Catalog, Product, validate

_ALIASES = {"codigo_barras": "gtin", "ean": "gtin", "codigo de barras": "gtin", "descricao do produto": "descricao",
            "cst icms": "icms_cst", "aliquota icms": "icms_aliquota", "cclasstrib": "c_class_trib",
            "cst ibs/cbs": "cst_ibs_cbs", "obs": "observacao"}


def _key(text) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().strip().lower()
    text = _ALIASES.get(text, text)
    return text.replace(" ", "_")


def _cell(field_name: str, value, line: int, errors: list[str], number_format: str = "") -> str:
    if value is None:
        return ""
    if field_name in _RATES and isinstance(value, (int, float)) and "%" in (number_format or ""):
        value = round(value * 100, 6)  # célula formatada como porcentagem: 18% vem como 0,18
    if field_name == "gtin" and isinstance(value, (int, float)):
        # Excel guarda o número exato (até 15 dígitos); só os zeros à esquerda se perdem
        if isinstance(value, float) and not value.is_integer():
            errors.append(f"Linha {line}: GTIN em formato numérico inválido; formate a coluna como texto.")
            return ""
        digits = str(int(value))
        # zeros à esquerda não mudam o dígito verificador: completa até o tamanho GTIN mais próximo
        return digits.zfill(8) if len(digits) <= 8 else digits.zfill(13) if len(digits) <= 13 else digits
    if isinstance(value, float) and value.is_integer() and field_name not in ("icms_aliquota", "pis_aliquota",
                                                                               "cofins_aliquota", "percentual_redbc",
                                                                               "icms_aliquota_reduzida"):
        value = int(value)
    text = str(value).strip()
    if isinstance(value, int) and field_name in _DIGITS:
        # número no Excel perde zeros à esquerda: completa até o menor tamanho válido do campo
        size = next((s for s in _DIGITS[field_name] if s >= len(text)), None)
        if size:
            text = text.zfill(size)
    return text


@dataclass
class ImportPreview:
    new: list[Product] = field(default_factory=list)
    same: int = 0
    changed: list[tuple[Product, Product]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def export_xlsx(products: list[Product], path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cadastro de impostos"
    ws.append(list(FIELDS) + ["cadastrado_por", "atualizado_em"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for p in products:
        ws.append([getattr(p, f) for f in FIELDS] + [p.cadastrado_por, p.atualizado_em])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.number_format = "@"  # texto: preserva zeros à esquerda ao reabrir no Excel
    for col, name in zip(ws.columns, ws[1]):
        ws.column_dimensions[col[0].column_letter].width = max(12, min(45, len(str(name.value)) + 4))
    wb.save(path)


def read_xlsx(path: Path, catalog: Catalog) -> ImportPreview:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return _read_rows(wb.active, catalog)
    finally:
        wb.close()


def _read_rows(ws, catalog: Catalog) -> ImportPreview:
    rows = ws.iter_rows()
    header = [_key(getattr(c, "value", None)) for c in next(rows, [])]
    if not {"gtin", "descricao", "ncm"} <= set(header):
        raise ValueError("A planilha precisa das colunas GTIN, descrição e NCM na primeira linha.")
    preview = ImportPreview()
    seen: set[str] = set()
    for line, cells in enumerate(rows, start=2):
        row = [getattr(c, "value", None) for c in cells]
        if not row or all(v in (None, "") for v in row):
            continue
        errors: list[str] = []
        data = {name: _cell(name, getattr(c, "value", None), line, errors, getattr(c, "number_format", ""))
                for name, c in zip(header, cells) if name in FIELDS}
        if errors:
            preview.errors.extend(errors)
            continue
        product, problems = validate(data)
        if product is None:
            preview.errors.append(f"Linha {line}: " + " ".join(problems))
            continue
        key = normalize14(product.gtin)
        if key in seen:
            preview.errors.append(f"Linha {line}: GTIN {product.gtin} repetido na planilha; mantida a primeira linha.")
            continue
        seen.add(key)
        current = catalog.get(product.gtin)
        if current is None:
            preview.new.append(product)
        elif current.taxes() == product.taxes():
            preview.same += 1
        else:
            preview.changed.append((current, product))
    return preview


def apply_import(preview: ImportPreview, catalog: Catalog, include_changed: bool, actor: str) -> int:
    count = 0
    for p in preview.new:
        catalog.upsert(p, actor)
        count += 1
    if include_changed:
        for _, p in preview.changed:
            catalog.upsert(p, actor)
            count += 1
    return count


def summary(preview: ImportPreview) -> str:
    parts = [f"{len(preview.new)} novo(s)", f"{preview.same} igual(is) ao cadastro",
             f"{len(preview.changed)} com impostos diferentes do cadastro"]
    if preview.errors:
        parts.append(f"{len(preview.errors)} linha(s) com erro")
    return ", ".join(parts) + "."


__all__ = ["ImportPreview", "export_xlsx", "read_xlsx", "apply_import", "summary", "LABELS"]

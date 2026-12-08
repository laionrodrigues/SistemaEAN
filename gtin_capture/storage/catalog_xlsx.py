"""Importar e exportar o cadastro de impostos: planilha Excel (.xlsx) ou arquivo JSON."""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

from ..engine.gtin import normalize14
from .catalog import _DIGITS, _RATES, FIELDS, LABELS, Catalog, Product, validate

_ALIASES = {"codigo_barras": "gtin", "ean": "gtin", "codigo de barras": "gtin", "descricao do produto": "descricao",
            "cst icms": "icms_cst", "aliquota icms": "icms_aliquota", "cclasstrib": "c_class_trib",
            "cst ibs/cbs": "cst_ibs_cbs", "obs": "observacao", "ibs_cbs cst": "cst_ibs_cbs",
            "ibs/cbs cst": "cst_ibs_cbs", "ibscbs cst": "cst_ibs_cbs"}


def _key(text) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().strip().lower()
    text = _ALIASES.get(text, text)
    return text.replace(" ", "_")


def _cell(field_name: str, value, label: str, errors: list[str], number_format: str = "") -> str:
    if value is None:
        return ""
    if field_name in _RATES and isinstance(value, (int, float)) and "%" in (number_format or ""):
        value = round(value * 100, 6)  # célula formatada como porcentagem: 18% vem como 0,18
    if field_name == "gtin" and isinstance(value, (int, float)):
        # Excel guarda o número exato (até 15 dígitos); só os zeros à esquerda se perdem
        if isinstance(value, float) and not value.is_integer():
            hint = "formate a coluna como texto" if label.startswith("Linha") else "escreva o GTIN entre aspas"
            errors.append(f"{label}: GTIN em formato numérico inválido; {hint}.")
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

    def items():
        for line, cells in enumerate(rows, start=2):
            values = [getattr(c, "value", None) for c in cells]
            if not values or all(v in (None, "") for v in values):
                continue
            yield f"Linha {line}", {name: (getattr(c, "value", None), getattr(c, "number_format", ""))
                                    for name, c in zip(header, cells) if name in FIELDS}
    return _build_preview(items(), catalog)


def _build_preview(items, catalog: Catalog) -> ImportPreview:
    """items: (rótulo da linha, {campo: (valor, formato do número)}) ou (rótulo, mensagem de erro)."""
    preview = ImportPreview()
    seen: set[str] = set()
    for label, raw in items:
        if isinstance(raw, str):
            preview.errors.append(f"{label}: {raw}")
            continue
        errors: list[str] = []
        data = {name: _cell(name, value, label, errors, fmt) for name, (value, fmt) in raw.items()}
        if errors:
            preview.errors.extend(errors)
            continue
        product, problems = validate(data)
        if product is None:
            preview.errors.append(f"{label}: " + " ".join(problems))
            continue
        key = normalize14(product.gtin)
        if key in seen:
            preview.errors.append(f"{label}: GTIN {product.gtin} repetido no arquivo; mantido o primeiro.")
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


def _field(outer: str, inner) -> str | None:
    """Nome do campo para uma chave do JSON, inclusive agrupada: {"icms": {"cst": ...}} -> icms_cst."""
    candidates = [_key(f"{outer} {inner}")] if outer else []
    candidates.append(_key(inner))
    for c in candidates:
        c = _ALIASES.get(c, c)
        if c in FIELDS:
            return c
    return None


def _flatten(obj: dict, outer: str = "") -> dict:
    out: dict = {}
    for k, v in obj.items():
        if isinstance(v, dict):
            for name, value in _flatten(v, _key(k)).items():
                out.setdefault(name, value)
        else:
            name = _field(outer, k)
            if name and name not in out:
                out[name] = (v, "")
    return out


def _json_products(data):
    """Aceita [produtos], {"produtos": [...]} (qualquer chave com lista) ou {"<gtin>": {...}}."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list) and any(isinstance(i, dict) for i in v)]
        if lists:
            return max(lists, key=len)
        by_gtin = [(k, v) for k, v in data.items() if isinstance(v, dict) and str(k).strip().isdigit()]
        if by_gtin:
            return [{"gtin": k, **v} for k, v in by_gtin]
        if _field("", "gtin") and any(_field("", k) == "gtin" for k in data):
            return [data]
    return []


def read_json(path: Path, catalog: Catalog) -> ImportPreview:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido (linha {exc.lineno}, coluna {exc.colno}): {exc.msg}.") from None
    products = _json_products(data)
    if not products:
        raise ValueError("O arquivo JSON não tem nenhum produto (esperado uma lista com GTIN, descrição e NCM).")

    def items():
        for n, item in enumerate(products, start=1):
            if not isinstance(item, dict):
                yield f"Item {n}", "não é um produto (esperado um objeto com GTIN, descrição e NCM)."
                continue
            yield f"Item {n}", _flatten(item)
    return _build_preview(items(), catalog)


def read_import(path: Path, catalog: Catalog) -> ImportPreview:
    """Lê .json ou .xlsx (pela extensão) e monta a prévia da importação."""
    if Path(path).suffix.lower() == ".json":
        return read_json(path, catalog)
    return read_xlsx(path, catalog)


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


__all__ = ["ImportPreview", "export_xlsx", "read_xlsx", "read_json", "read_import", "apply_import", "summary",
           "LABELS"]

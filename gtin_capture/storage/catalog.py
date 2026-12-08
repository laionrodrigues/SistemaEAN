"""Cadastro local de produtos com impostos (catalogo_v10.json)."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import asdict, dataclass, fields
from datetime import datetime

from ..engine.gtin import is_valid_gtin, normalize14
from .history import now_iso
from .paths import atomic_write_text, data_dir

FILE_NAME = "catalogo_v10.json"
FIELDS = ("gtin", "descricao", "ncm", "cest", "cfop", "icms_cst", "icms_aliquota", "percentual_redbc",
          "icms_aliquota_reduzida", "cbenef", "pis_cst", "pis_aliquota", "cofins_cst", "cofins_aliquota",
          "natureza_receita", "cst_ibs_cbs", "c_class_trib", "observacao")
LABELS = {
    "gtin": "GTIN", "descricao": "descrição", "ncm": "NCM", "cest": "CEST", "cfop": "CFOP",
    "icms_cst": "CST do ICMS", "icms_aliquota": "alíquota do ICMS", "percentual_redbc": "% de redução da BC",
    "icms_aliquota_reduzida": "alíquota reduzida do ICMS", "cbenef": "cBenef", "pis_cst": "CST do PIS",
    "pis_aliquota": "alíquota do PIS", "cofins_cst": "CST da COFINS", "cofins_aliquota": "alíquota da COFINS",
    "natureza_receita": "natureza da receita", "cst_ibs_cbs": "CST IBS/CBS", "c_class_trib": "cClassTrib",
    "observacao": "observação",
}
_DIGITS = {"ncm": (8,), "cest": (7,), "cfop": (4,), "icms_cst": (2, 3), "pis_cst": (2,), "cofins_cst": (2,),
           "cst_ibs_cbs": (3,), "c_class_trib": (6,), "natureza_receita": (3,)}
_RATES = ("icms_aliquota", "percentual_redbc", "icms_aliquota_reduzida", "pis_aliquota", "cofins_aliquota")
log = logging.getLogger("gtin.catalog")


@dataclass
class Product:
    gtin: str = ""
    descricao: str = ""
    ncm: str = ""
    cest: str = ""
    cfop: str = ""
    icms_cst: str = ""
    icms_aliquota: str = ""
    percentual_redbc: str = ""
    icms_aliquota_reduzida: str = ""
    cbenef: str = ""
    pis_cst: str = ""
    pis_aliquota: str = ""
    cofins_cst: str = ""
    cofins_aliquota: str = ""
    natureza_receita: str = ""
    cst_ibs_cbs: str = ""
    c_class_trib: str = ""
    observacao: str = ""
    cadastrado_por: str = ""
    atualizado_em: str = ""

    def taxes(self) -> dict:
        """Campos do produto sem o GTIN (para comparar dois cadastros do mesmo GTIN, com ou sem zeros à esquerda)."""
        return {f: getattr(self, f) for f in FIELDS if f != "gtin"}


def _clean(field: str, value) -> str:
    text = "" if value is None else str(value).strip()
    if field in _DIGITS or field == "gtin":
        text = re.sub(r"[.\s\-]", "", text)
    if field in _RATES and text:
        text = text.replace("%", "").replace(",", ".").strip()
    return text


def validate(data: dict) -> tuple[Product | None, list[str]]:
    values = {f: _clean(f, data.get(f, "")) for f in FIELDS}
    errors = []
    if not is_valid_gtin(values["gtin"]):
        errors.append("GTIN inválido: confira os dígitos.")
    if not values["descricao"]:
        errors.append("Informe a descrição.")
    if not values["ncm"]:
        errors.append("Informe o NCM.")
    for f, sizes in _DIGITS.items():
        v = values[f]
        if v and (not v.isdigit() or len(v) not in sizes):
            tamanho = " ou ".join(str(s) for s in sizes)
            label = LABELS[f]
            errors.append(f"{label[0].upper()}{label[1:]} deve ter {tamanho} dígitos.")
    for f in _RATES:
        v = values[f]
        if not v:
            continue
        try:
            n = float(v)
        except ValueError:
            errors.append(f"A {LABELS[f]} deve ser um número (ex.: 19 ou 1,65).")
            continue
        if not 0 <= n <= 100:
            errors.append(f"A {LABELS[f]} deve estar entre 0 e 100.")
        else:
            values[f] = f"{n:g}"
    if errors:
        return None, errors
    return Product(**values), []


class Catalog:
    def __init__(self) -> None:
        self._items: dict[str, Product] = {}
        self.save_disabled = False

    @property
    def path(self):
        return data_dir() / FILE_NAME

    def load(self) -> list[str]:
        path = self.path
        self._items = {}
        if not path.exists():
            return []
        text = None
        for _ in range(5):
            try:
                text = path.read_text(encoding="utf-8")
                break
            except OSError:
                time.sleep(0.2)
        if text is None:
            self.save_disabled = True
            return ["O cadastro de impostos não pôde ser lido (arquivo em uso). Alterações desta sessão não serão salvas."]
        try:
            raw = json.loads(text)
            known = {f.name for f in fields(Product)}
            for item in raw:
                p = Product(**{k: str(v) for k, v in item.items() if k in known})
                if is_valid_gtin(p.gtin):
                    self._items[normalize14(p.gtin)] = p
            return []
        except Exception:
            log.exception("catalogo_v10.json inválido")
            self.save_disabled = True
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            return [f"O cadastro de impostos está corrompido e não foi alterado. Restaure {FILE_NAME}.bak "
                    f"ou guarde o arquivo como catalogo.corrupt-{stamp}.json e reabra o programa."]

    def get(self, gtin: str) -> Product | None:
        return self._items.get(normalize14(gtin)) if gtin else None

    def __contains__(self, gtin: str) -> bool:
        return bool(gtin) and normalize14(gtin) in self._items

    def upsert(self, product: Product, actor: str = "") -> None:
        product.cadastrado_por = actor or product.cadastrado_por or os.environ.get("USERNAME", "")
        product.atualizado_em = now_iso()
        self._items[normalize14(product.gtin)] = product

    def delete(self, gtin: str) -> None:
        self._items.pop(normalize14(gtin), None)

    def all(self) -> list[Product]:
        return sorted(self._items.values(), key=lambda p: p.descricao.lower())

    def save(self) -> bool:
        if self.save_disabled:
            return False
        try:
            atomic_write_text(self.path, json.dumps([asdict(p) for p in self.all()], ensure_ascii=False, indent=1))
            return True
        except Exception:
            log.exception("falha ao gravar o cadastro de impostos")
            return False

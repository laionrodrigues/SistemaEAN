"""Texto dos impostos pronto para colar no WhatsApp do cliente."""
from __future__ import annotations

from ..storage.catalog import Product


def _pct(value: str) -> str:
    return value.replace(".", ",") + "%"


def _ncm(v: str) -> str:
    return f"{v[:4]}.{v[4:6]}.{v[6:]}" if len(v) == 8 else v


def _cest(v: str) -> str:
    return f"{v[:2]}.{v[2:5]}.{v[5:]}" if len(v) == 7 else v


def _join(parts: list[str], sep: str = " · ") -> str:
    return sep.join(p for p in parts if p)


def format_taxes(p: Product) -> str:
    lines = [p.descricao, _join([f"GTIN {p.gtin}", f"NCM {_ncm(p.ncm)}", p.cest and f"CEST {_cest(p.cest)}"])]

    rate = ""
    if p.icms_aliquota:
        rate = _pct(p.icms_aliquota)
        if p.icms_aliquota_reduzida:
            rate += f" (reduzida {_pct(p.icms_aliquota_reduzida)})"
        elif p.percentual_redbc:
            rate += f" (red. BC {_pct(p.percentual_redbc)})"
    icms = _join([p.icms_cst and f"CST {p.icms_cst}", rate, p.cfop and f"CFOP {p.cfop}",
                  p.cbenef and f"cBenef {p.cbenef}"])
    if icms:
        lines.append(f"ICMS: {icms}")

    pis = _join([p.pis_cst and f"CST {p.pis_cst}", p.pis_aliquota and _pct(p.pis_aliquota)])
    cofins = _join([p.cofins_cst and f"CST {p.cofins_cst}", p.cofins_aliquota and _pct(p.cofins_aliquota)])
    contrib = _join([pis and f"PIS: {pis}", cofins and f"COFINS: {cofins}"], " | ")
    if p.natureza_receita:
        contrib = _join([contrib, f"Nat. receita {p.natureza_receita}"])
    if contrib:
        lines.append(contrib)

    reforma = _join([p.cst_ibs_cbs and f"CST {p.cst_ibs_cbs}", p.c_class_trib and f"cClassTrib {p.c_class_trib}"])
    if reforma:
        lines.append(f"IBS/CBS: {reforma}")
    if p.observacao:
        lines.append(f"Obs.: {p.observacao}")
    return "\n".join(lines)

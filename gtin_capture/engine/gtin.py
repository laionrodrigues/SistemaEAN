"""Validação e normalização de GTIN (EAN-8, UPC-A, EAN-13, GTIN-14)."""
from __future__ import annotations

import re

VALID_LENGTHS = (8, 12, 13, 14)
_SEPARATORS = re.compile(r"[\s.\-]")


def check_digit(body: str) -> int:
    """Dígito verificador GS1 dos dígitos sem o verificador."""
    total = sum(int(ch) * (3 if i % 2 == 0 else 1) for i, ch in enumerate(reversed(body)))
    return (10 - total % 10) % 10


def is_valid_gtin(code: str) -> bool:
    if not isinstance(code, str) or not code.isascii() or not code.isdigit():
        return False
    if len(code) not in VALID_LENGTHS:
        return False
    return check_digit(code[:-1]) == int(code[-1])


def normalize14(code: str) -> str:
    return code.zfill(14)


def expand_upce(code: str) -> str | None:
    """UPC-E de 8 dígitos (sistema 0 ou 1) para UPC-A de 12 dígitos."""
    if len(code) != 8 or not code.isdigit() or code[0] not in "01":
        return None
    ns, d, check = code[0], code[1:7], code[7]
    last = d[5]
    if last in "012":
        body = d[0:2] + last + "0000" + d[2:5]
    elif last == "3":
        body = d[0:3] + "00000" + d[3:5]
    elif last == "4":
        body = d[0:4] + "00000" + d[4]
    else:
        body = d[0:5] + "0000" + last
    upca = ns + body + check
    return upca if is_valid_gtin(upca) else None


_NCM_DOTTED = re.compile(r"\d{4}\.\d{2}\.\d{2}")


def clean_clipboard_text(text: str) -> str | None:
    """Aceita o texto só se, sem espaços/pontos/hífens, for exatamente um GTIN."""
    if not isinstance(text, str):
        return None
    if _NCM_DOTTED.fullmatch(text.strip()):
        return None  # NCM copiado do portal (0000.00.00), não um GTIN
    cleaned = _SEPARATORS.sub("", text)
    return cleaned if is_valid_gtin(cleaned) else None

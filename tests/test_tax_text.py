from gtin_capture.storage.catalog import validate
from gtin_capture.ui.tax_text import format_taxes


def test_full_text():
    p, _ = validate({
        "gtin": "7891000315507", "descricao": "Arroz Integral 1kg", "ncm": "10063021", "cest": "0100100",
        "cfop": "5102", "icms_cst": "20", "icms_aliquota": "19", "icms_aliquota_reduzida": "12",
        "cbenef": "GO821003", "pis_cst": "01", "pis_aliquota": "1,65", "cofins_cst": "01",
        "cofins_aliquota": "7,6", "cst_ibs_cbs": "000", "c_class_trib": "000001", "observacao": "Cesta básica",
    })
    assert format_taxes(p) == (
        "Arroz Integral 1kg\n"
        "GTIN 7891000315507 · NCM 1006.30.21 · CEST 01.001.00\n"
        "ICMS: CST 20 · 19% (reduzida 12%) · CFOP 5102 · cBenef GO821003\n"
        "PIS: CST 01 · 1,65% | COFINS: CST 01 · 7,6%\n"
        "IBS/CBS: CST 000 · cClassTrib 000001\n"
        "Obs.: Cesta básica"
    )


def test_minimal_text():
    p, _ = validate({"gtin": "96385074", "descricao": "Bala", "ncm": "17049020"})
    assert format_taxes(p) == "Bala\nGTIN 96385074 · NCM 1704.90.20"


def test_redbc_without_reduced_rate():
    p, _ = validate({"gtin": "96385074", "descricao": "Bala", "ncm": "17049020", "icms_cst": "20",
                     "icms_aliquota": "19", "percentual_redbc": "36,84"})
    assert "ICMS: CST 20 · 19% (red. BC 36,84%)" in format_taxes(p)

import openpyxl
import pytest

from gtin_capture.storage.catalog import FIELDS, Catalog, validate
from gtin_capture.storage.catalog_xlsx import apply_import, export_xlsx, read_xlsx


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    monkeypatch.setenv("GTIN_DATA_DIR", str(tmp_path / "data"))
    c = Catalog()
    c.load()
    return c


def prod(gtin="7891000315507", **kw):
    return validate({"gtin": gtin, "descricao": "Arroz", "ncm": "10063021", **kw})[0]


def sheet(path, rows, header=FIELDS):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(list(header))
    for r in rows:
        ws.append(r)
    wb.save(path)


def test_export_then_import_roundtrip(tmp_path, catalog):
    export_xlsx([prod(icms_cst="20", pis_aliquota="1,65"), prod("96385074")], tmp_path / "c.xlsx")
    preview = read_xlsx(tmp_path / "c.xlsx", catalog)
    assert len(preview.new) == 2 and preview.errors == []
    assert apply_import(preview, catalog, include_changed=False, actor="ana") == 2
    assert catalog.get("7891000315507").pis_aliquota == "1.65"
    assert catalog.get("96385074").cadastrado_por == "ana"


def test_preview_counts_new_same_changed(tmp_path, catalog):
    catalog.upsert(prod(icms_cst="20"))
    catalog.upsert(prod("96385074"))
    export_xlsx([prod(icms_cst="00"), prod("96385074"), prod("17891000315504")], tmp_path / "c.xlsx")
    preview = read_xlsx(tmp_path / "c.xlsx", catalog)
    assert (len(preview.new), preview.same, len(preview.changed)) == (1, 1, 1)
    old, new = preview.changed[0]
    assert (old.icms_cst, new.icms_cst) == ("20", "00")


def test_apply_without_changed_keeps_old(tmp_path, catalog):
    catalog.upsert(prod(icms_cst="20"))
    export_xlsx([prod(icms_cst="00")], tmp_path / "c.xlsx")
    preview = read_xlsx(tmp_path / "c.xlsx", catalog)
    assert apply_import(preview, catalog, include_changed=False, actor="x") == 0
    assert catalog.get("7891000315507").icms_cst == "20"
    assert apply_import(preview, catalog, include_changed=True, actor="x") == 1
    assert catalog.get("7891000315507").icms_cst == "00"


def test_numeric_ncm_recovers_zero(tmp_path, catalog):
    sheet(tmp_path / "n.xlsx", [["7891000315507", "Feijão", 7133100]], header=("GTIN", "Descrição", "NCM"))
    preview = read_xlsx(tmp_path / "n.xlsx", catalog)
    assert preview.errors == [] and preview.new[0].ncm == "07133100"


def test_scientific_display_gtin_is_exact(tmp_path, catalog):
    # o Excel só *mostra* 7,891E+12; o número guardado tem todos os dígitos
    sheet(tmp_path / "s.xlsx", [[7.891000315507e12, "Feijão", "07133100"]], header=("gtin", "descricao", "ncm"))
    preview = read_xlsx(tmp_path / "s.xlsx", catalog)
    assert preview.errors == [] and preview.new[0].gtin == "7891000315507"


def test_numeric_gtin_recovers_leading_zero(tmp_path, catalog):
    catalog.upsert(prod("036000291452"))
    sheet(tmp_path / "z.xlsx", [[36000291452, "Arroz", "10063021"], [6385071, "Bala", "17049020"]],
          header=("gtin", "descricao", "ncm"))
    preview = read_xlsx(tmp_path / "z.xlsx", catalog)
    assert preview.errors == []
    assert preview.same == 1  # mesmo produto já cadastrado com o zero
    assert preview.new[0].gtin == "06385071"


def test_fractional_gtin_rejected(tmp_path, catalog):
    sheet(tmp_path / "f.xlsx", [[7891000.5, "X", "07133100"]], header=("gtin", "descricao", "ncm"))
    preview = read_xlsx(tmp_path / "f.xlsx", catalog)
    assert preview.new == [] and preview.errors == ["Linha 2: GTIN em formato numérico inválido; formate a coluna como texto."]


def test_integer_gtin_accepted(tmp_path, catalog):
    sheet(tmp_path / "i.xlsx", [[7891000315507, "Feijão", "07133100"]], header=("GTIN", "Descrição", "NCM"))
    assert read_xlsx(tmp_path / "i.xlsx", catalog).new[0].gtin == "7891000315507"


def test_invalid_rows_listed(tmp_path, catalog):
    sheet(tmp_path / "e.xlsx", [["123", "X", "1"], ["7891000315507", "Ok", "10063021"]], header=("GTIN", "Descrição", "NCM"))
    preview = read_xlsx(tmp_path / "e.xlsx", catalog)
    assert len(preview.new) == 1 and preview.errors[0].startswith("Linha 2:")


def test_missing_required_columns(tmp_path, catalog):
    sheet(tmp_path / "m.xlsx", [["x"]], header=("produto",))
    with pytest.raises(ValueError, match="GTIN, descrição e NCM"):
        read_xlsx(tmp_path / "m.xlsx", catalog)


def test_duplicate_detected_with_and_without_leading_zero(tmp_path, catalog):
    sheet(tmp_path / "d.xlsx", [["036000291452", "A", "10063021"], ["0036000291452", "B", "10063021"]],
          header=["gtin", "descricao", "ncm"])
    preview = read_xlsx(tmp_path / "d.xlsx", catalog)
    assert [p.descricao for p in preview.new] == ["A"]
    assert len(preview.errors) == 1 and "repetido" in preview.errors[0]


def test_percent_formatted_rate_is_read_as_percent(tmp_path, catalog):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["gtin", "descricao", "ncm", "icms_aliquota", "pis_aliquota"])
    ws.append(["7891000315507", "Arroz", "10063021", 0.18, 1.65])
    ws["D2"].number_format = "0%"
    wb.save(tmp_path / "p.xlsx")
    p = read_xlsx(tmp_path / "p.xlsx", catalog).new[0]
    assert p.icms_aliquota == "18"
    assert p.pis_aliquota == "1.65"


def test_numeric_code_fields_get_leading_zeros(tmp_path, catalog):
    sheet(tmp_path / "z.xlsx", [["7891000315507", "Arroz", "10063021", 1, 1, 0, 1, 1]],
          header=["gtin", "descricao", "ncm", "pis_cst", "cofins_cst", "cst_ibs_cbs", "c_class_trib",
                  "natureza_receita"])
    preview = read_xlsx(tmp_path / "z.xlsx", catalog)
    assert preview.errors == []
    p = preview.new[0]
    assert (p.pis_cst, p.cofins_cst, p.cst_ibs_cbs, p.c_class_trib, p.natureza_receita) == \
        ("01", "01", "000", "000001", "001")


def test_header_error_releases_file(tmp_path, catalog):
    sheet(tmp_path / "h.xlsx", [["x"]], header=["outra"])
    with pytest.raises(ValueError):
        read_xlsx(tmp_path / "h.xlsx", catalog)
    (tmp_path / "h.xlsx").unlink()  # no Windows falha se o arquivo ainda estiver aberto

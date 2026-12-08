import json

import pytest

from gtin_capture.storage.catalog import Catalog, validate
from gtin_capture.storage.catalog_xlsx import apply_import, read_import


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    monkeypatch.setenv("GTIN_DATA_DIR", str(tmp_path / "data"))
    c = Catalog()
    c.load()
    return c


def write(tmp_path, data, name="p.json", encoding="utf-8"):
    path = tmp_path / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding=encoding)
    return path


def test_list_of_products(tmp_path, catalog):
    path = write(tmp_path, [
        {"GTIN": "7891000315507", "Descrição": "Arroz", "NCM": "1006.30.21", "CST ICMS": "20", "Alíquota ICMS": "19"},
        {"ean": 96385074, "descricao": "Café", "ncm": 9012100},
    ])
    preview = read_import(path, catalog)
    assert preview.errors == []
    arroz, cafe = preview.new
    assert (arroz.ncm, arroz.icms_cst, arroz.icms_aliquota) == ("10063021", "20", "19")
    assert (cafe.gtin, cafe.ncm) == ("96385074", "09012100")


def test_products_inside_a_key_with_grouped_taxes(tmp_path, catalog):
    path = write(tmp_path, {"produtos": [{
        "gtin": "7891000315507", "descricao": "Arroz", "ncm": "10063021",
        "icms": {"cst": "20", "aliquota": 19, "cfop": "5102"},
        "pis": {"cst": "01", "aliquota": 1.65}, "cofins": {"cst": "01", "aliquota": 7.6},
        "ibs_cbs": {"cst": "000", "cClassTrib": "000001"},
    }]})
    p = read_import(path, catalog).new[0]
    assert (p.icms_cst, p.icms_aliquota, p.cfop) == ("20", "19", "5102")
    assert (p.pis_cst, p.pis_aliquota, p.cofins_aliquota) == ("01", "1.65", "7.6")
    assert (p.cst_ibs_cbs, p.c_class_trib) == ("000", "000001")


def test_object_keyed_by_gtin(tmp_path, catalog):
    path = write(tmp_path, {"7891000315507": {"descricao": "Arroz", "ncm": "10063021"},
                            "96385074": {"descricao": "Café", "ncm": "09012100"}})
    assert sorted(p.gtin for p in read_import(path, catalog).new) == ["7891000315507", "96385074"]


def test_own_catalog_file_and_utf8_bom(tmp_path, catalog):
    p = validate({"gtin": "7891000315507", "descricao": "Arroz", "ncm": "10063021", "icms_cst": "20"})[0]
    catalog.upsert(p, "ana")
    catalog.save()
    copy = tmp_path / "copia.json"
    copy.write_text(catalog.path.read_text(encoding="utf-8"), encoding="utf-8-sig")
    other = Catalog.__new__(Catalog)
    other._items, other.save_disabled = {}, False
    preview = read_import(copy, other)
    assert [x.gtin for x in preview.new] == ["7891000315507"]
    assert read_import(copy, catalog).same == 1


def test_bad_items_are_listed_not_fatal(tmp_path, catalog):
    path = write(tmp_path, [{"gtin": "123", "descricao": "X", "ncm": "1"}, "texto solto",
                            {"gtin": "7891000315507", "descricao": "Arroz", "ncm": "10063021"},
                            {"gtin": "07891000315507", "descricao": "Arroz 2", "ncm": "10063021"}])
    preview = read_import(path, catalog)
    assert [p.descricao for p in preview.new] == ["Arroz"]
    assert len(preview.errors) == 3
    assert preview.errors[0].startswith("Item 1:")
    assert "repetido" in preview.errors[2]
    assert apply_import(preview, catalog, include_changed=False, actor="ana") == 1


def test_invalid_json_message(tmp_path, catalog):
    path = tmp_path / "ruim.json"
    path.write_text('[{"gtin": "789",}', encoding="utf-8")
    with pytest.raises(ValueError, match="JSON inválido"):
        read_import(path, catalog)


def test_json_without_products(tmp_path, catalog):
    with pytest.raises(ValueError, match="nenhum produto"):
        read_import(write(tmp_path, {"meta": {"x": 1}}), catalog)


def test_xlsx_still_goes_through_read_import(tmp_path, catalog):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["gtin", "descricao", "ncm"])
    wb.active.append(["7891000315507", "Arroz", "10063021"])
    wb.save(tmp_path / "a.xlsx")
    assert len(read_import(tmp_path / "a.xlsx", catalog).new) == 1

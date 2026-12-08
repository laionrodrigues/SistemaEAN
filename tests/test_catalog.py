import json
from pathlib import Path

import pytest

from gtin_capture.storage.catalog import FIELDS, Catalog, validate


@pytest.fixture
def data(tmp_path, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setenv("GTIN_DATA_DIR", str(d))
    return d


def base(**kw):
    return {"gtin": "7891000315507", "descricao": "Arroz Integral 1kg", "ncm": "10063021", **kw}


def test_fields_match_spec():
    assert FIELDS[:3] == ("gtin", "descricao", "ncm")
    assert "c_class_trib" in FIELDS and "observacao" in FIELDS


def test_validate_required():
    p, errors = validate({"gtin": "", "descricao": "", "ncm": ""})
    assert p is None
    assert any("GTIN" in e for e in errors) and any("descrição" in e for e in errors) and any("NCM" in e for e in errors)


def test_validate_normalizes():
    p, errors = validate(base(ncm="1006.30.21", cest="01.001.00", pis_aliquota="1,65", icms_cst=" 20 "))
    assert errors == []
    assert (p.ncm, p.cest, p.pis_aliquota, p.icms_cst) == ("10063021", "0100100", "1.65", "20")


def test_validate_rejects_bad_aliquota():
    p, errors = validate(base(icms_aliquota="abc", cfop="51"))
    assert p is None
    assert any("alíquota do ICMS" in e for e in errors) and any("CFOP" in e for e in errors)


def test_roundtrip_and_bak(data):
    c = Catalog()
    c.load()
    c.upsert(validate(base(icms_cst="20"))[0])
    assert c.save()
    c.upsert(validate(base(icms_cst="00"))[0])
    assert c.save()
    c2 = Catalog()
    c2.load()
    assert c2.get("7891000315507").icms_cst == "00"
    assert (data / "catalogo_v10.json.bak").exists()


def test_get_by_normalized_gtin(data):
    c = Catalog()
    c.load()
    c.upsert(validate(base(gtin="036000291452"))[0])
    assert c.get("0036000291452") is not None
    assert "0036000291452" in c


def test_corrupt_file_not_overwritten(data):
    (data / "catalogo_v10.json").write_text("{quebrado", encoding="utf-8")
    c = Catalog()
    warnings = c.load()
    assert warnings and c.save_disabled
    c.upsert(validate(base())[0])
    assert c.save() is False
    assert (data / "catalogo_v10.json").read_text(encoding="utf-8") == "{quebrado"


def test_locked_file_disables_save(data, monkeypatch):
    (data / "catalogo_v10.json").write_text(json.dumps([]), encoding="utf-8")
    real = Path.read_text

    def locked(self, *a, **k):
        if self.name == "catalogo_v10.json":
            raise PermissionError("em uso")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", locked)
    c = Catalog()
    assert c.load() and c.save_disabled

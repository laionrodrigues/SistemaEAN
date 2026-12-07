import json
import os

import pytest

from gtin_capture.storage.history import History, Record


@pytest.fixture
def data(tmp_path, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setenv("GTIN_DATA_DIR", str(d))
    return d


def rec(code, source="F8"):
    return Record(code=code, source=source, read_at="2026-12-07T10:00:00", confidence="high")


def test_import_97_once(data):
    old = json.dumps([{"code": "7891000315507", "source": "Ctrl+C"},
                      {"code": "7891000315508", "source": "x"},  # dígito inválido
                      {"code": "96385074", "source": "tela"}], ensure_ascii=False)
    (data / "history.json").write_text(old, encoding="utf-8")
    before = (data / "history.json").read_bytes()

    h = History()
    h.load()
    assert [r.code for r in h.records] == ["7891000315507", "96385074"]
    assert all(r.source == "9.7" and r.confidence == "high" for r in h.records)
    assert (data / "history_v10.json").exists()
    assert (data / "history.json").read_bytes() == before

    h.remove(["96385074"])
    h.save()
    h2 = History()
    h2.load()
    assert [r.code for r in h2.records] == ["7891000315507"]  # não reimporta


def test_add_and_reload(data):
    h = History()
    h.load()
    assert h.add(rec("7891000315507"))
    assert h.save()
    h2 = History()
    h2.load()
    assert h2.records == [rec("7891000315507")]


def test_duplicate_normalized(data):
    h = History()
    h.load()
    assert h.add(rec("036000291452"))
    assert not h.add(rec("0036000291452"))
    assert len(h.records) == 1


def test_remove_and_clear(data):
    h = History()
    h.load()
    h.add(rec("7891000315507"))
    h.add(rec("96385074"))
    h.remove(["7891000315507"])
    assert [r.code for r in h.records] == ["96385074"]
    assert h.add(rec("7891000315507"))  # pode voltar depois de removido
    h.clear()
    assert h.records == []


def test_corrupt_recovers_bak(data):
    h = History()
    h.load()
    h.add(rec("7891000315507"))
    h.save()
    h.add(rec("96385074"))
    h.save()  # .bak tem só o primeiro
    (data / "history_v10.json").write_text("{corrompido", encoding="utf-8")

    h2 = History()
    warnings = h2.load()
    assert [r.code for r in h2.records] == ["7891000315507"]
    assert any("backup" in w for w in warnings)
    assert list(data.glob("history.corrupt-*.json"))


def test_corrupt_no_bak_preserves_file(data):
    (data / "history_v10.json").write_text("[{lixo", encoding="utf-8")
    h = History()
    warnings = h.load()
    assert h.records == []
    assert any("preservado" in w for w in warnings)
    corrupt = list(data.glob("history.corrupt-*.json"))
    assert corrupt and corrupt[0].read_text(encoding="utf-8") == "[{lixo"


def test_save_failure_keeps_memory(data, monkeypatch):
    h = History()
    h.load()
    h.add(rec("7891000315507"))

    def boom(*a, **k):
        raise PermissionError("bloqueado")

    monkeypatch.setattr(os, "replace", boom)
    assert h.save() is False
    assert [r.code for r in h.records] == ["7891000315507"]
    monkeypatch.undo()
    monkeypatch.setenv("GTIN_DATA_DIR", str(data))
    h.add(rec("96385074"))
    assert h.save() is True
    h2 = History()
    h2.load()
    assert [r.code for r in h2.records] == ["7891000315507", "96385074"]


def test_locked_file_is_not_treated_as_corrupt(data, monkeypatch):
    from pathlib import Path

    h = History()
    h.load()
    h.add(rec("7891000315507"))
    h.save()
    h.add(rec("96385074"))
    h.save()
    real_read = Path.read_text

    def locked(self, *a, **k):
        if self.name == "history_v10.json":
            raise PermissionError("arquivo em uso")
        return real_read(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", locked)
    h2 = History()
    warnings = h2.load()
    assert any("não pôde ser lido" in w for w in warnings)
    assert h2.save_disabled
    h2.add(rec("17891000315504"))
    assert h2.save() is False  # nunca sobrescreve um arquivo que não conseguiu ler
    monkeypatch.undo()
    monkeypatch.setenv("GTIN_DATA_DIR", str(data))
    h3 = History()
    h3.load()
    assert [r.code for r in h3.records] == ["7891000315507", "96385074"]
    assert not list(data.glob("history.corrupt-*.json"))


def test_corrupt_but_rename_fails_does_not_overwrite(data, monkeypatch):
    (data / "history_v10.json").write_text("[{lixo", encoding="utf-8")
    real_replace = os.replace

    def fail_rename(src, dst):
        if "corrupt" in str(dst):
            raise PermissionError("em uso")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", fail_rename)
    h = History()
    warnings = h.load()
    assert not any("preservado" in w for w in warnings)
    assert h.save_disabled and h.save() is False
    assert (data / "history_v10.json").read_text(encoding="utf-8") == "[{lixo"

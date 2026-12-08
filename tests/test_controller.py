import pytest

from gtin_capture.engine.types import Read, ScanResult
from gtin_capture.storage.history import History
from gtin_capture.storage.settings import Settings
from gtin_capture.ui.controller import Controller, Copied, NeedChoice, NeedConfirm, NotFound, Status


def read(code, conf="high", method="barcode"):
    return Read(code=code, method=method, confidence=conf, box=(0, 0, 1, 1), crop_png=b"")


@pytest.fixture
def ctl(tmp_path, monkeypatch):
    monkeypatch.setenv("GTIN_DATA_DIR", str(tmp_path))
    h = History()
    h.load()
    copied = []
    c = Controller(h, Settings(timeout_s=13), copied.append)
    c.copied = copied
    return c


def test_high_copies_and_adds(ctl):
    act = ctl.on_result("F8", ScanResult("ok", [read("7891000315507")]))
    assert act == Copied("7891000315507", "GTIN copiado: 7891000315507")
    assert ctl.copied == ["7891000315507"]
    assert [r.code for r in ctl.history.records] == ["7891000315507"]
    assert ctl.history.records[0].source == "F8"


def test_duplicate_still_copies(ctl):
    ctl.on_result("F8", ScanResult("ok", [read("7891000315507")]))
    act = ctl.on_result("F7", ScanResult("ok", [read("7891000315507")]))
    assert act == Copied("7891000315507", "7891000315507 já estava na lista — copiado.")
    assert ctl.copied == ["7891000315507", "7891000315507"]
    assert len(ctl.history.records) == 1


def test_medium_needs_confirm(ctl):
    r = read("7891000315507", "medium", "ocr")
    act = ctl.on_result("F8", ScanResult("ok", [r]))
    assert act == NeedConfirm(r, "F8")
    assert ctl.copied == [] and ctl.history.records == []
    assert ctl.confirm("7891000315507", "F8") == Copied("7891000315507", "GTIN copiado: 7891000315507")
    assert ctl.history.records[0].confidence == "medium"


def test_confirm_rejects_invalid(ctl):
    act = ctl.confirm("7891000315508", "F8")
    assert act == Status("Número inválido: confira os dígitos.", "danger")
    assert ctl.copied == []


def test_ambiguous_needs_choice(ctl):
    rs = [read("7891000315507"), read("96385074")]
    assert ctl.on_result("Ctrl+F8", ScanResult("ambiguous", rs)) == NeedChoice(rs, "Ctrl+F8")


def test_not_found_hint_text(ctl):
    act = ctl.on_result("F8", ScanResult("not_found", []))
    assert act == NotFound("GTIN não identificado. Tente: clique direito na foto → Copiar imagem → F7")


def test_cancel_and_error(ctl):
    assert ctl.on_result("F8", ScanResult("cancelled", [])) == Status("Leitura cancelada.", "warning")
    assert ctl.on_result("F8", ScanResult("error", [], message="Erro na leitura: x")) == Status("Erro na leitura: x", "danger")


def test_timeout_message_uses_setting(ctl):
    ctl.settings.timeout_s = 20
    act = ctl.on_result("F8", ScanResult("timeout", []))
    assert act == Status("Tempo limite de 20 segundos atingido. Leitura encerrada.", "warning")


def test_batch_never_copies(ctl):
    ctl.start_batch()
    ctl.on_batch_result("a.jpg", ScanResult("ok", [read("7891000315507")]))
    ctl.on_batch_result("b.jpg", ScanResult("ok", [read("96385074", "medium", "ocr")]))
    ctl.on_batch_result("c.jpg", ScanResult("not_found", []))
    ctl.on_batch_result("d.jpg", ScanResult("ok", [read("7891000315507")]))  # duplicado
    assert ctl.copied == []
    assert [(r.code, r.confidence, r.source) for r in ctl.history.records] == [
        ("7891000315507", "high", "Importação"), ("96385074", "conferir", "Importação")]
    assert ctl.batch_summary() == Status("Importação concluída: 2 novo(s), 1 a conferir, 1 não lido(s): c.jpg", "warning")


def test_clipboard_text_capture(ctl):
    assert ctl.on_clipboard_text(" 789.1000.315-507 ") == Status("GTIN capturado pelo Ctrl+C: 7891000315507", "success")
    assert ctl.history.records[0].source == "Ctrl+C"
    assert ctl.on_clipboard_text("Pedido 123") is None


def test_clipboard_ignores_own_copy(ctl):
    ctl.on_result("F8", ScanResult("ok", [read("7891000315507")]))
    ctl.history.clear()
    assert ctl.on_clipboard_text("7891000315507") is None
    assert ctl.history.records == []


def test_clipboard_capture_disabled(ctl):
    ctl.settings.clipboard_text_capture = False
    assert ctl.on_clipboard_text("7891000315507") is None


def test_save_failure_warns(ctl, monkeypatch):
    monkeypatch.setattr(ctl.history, "save", lambda: False)
    act = ctl.on_result("F8", ScanResult("ok", [read("7891000315507")]))
    assert act == Copied("7891000315507", "GTIN copiado: 7891000315507 (histórico não foi salvo; nova tentativa no próximo)")


def test_clipboard_busy_is_reported_not_copied(tmp_path, monkeypatch):
    monkeypatch.setenv("GTIN_DATA_DIR", str(tmp_path))
    h = History()
    h.load()

    def busy(_):
        raise OSError("área de transferência ocupada")

    c = Controller(h, Settings(), busy)
    act = c.on_result("F8", ScanResult("ok", [read("7891000315507")]))
    assert act == Status("7891000315507 está na lista, mas NÃO foi copiado (área de transferência ocupada). "
                         "Use 'Copiar selecionados'.", "danger")
    assert [r.code for r in h.records] == ["7891000315507"]


def test_review_invalid_keeps_record(ctl):
    ctl.start_batch()
    ctl.on_batch_result("b.jpg", ScanResult("ok", [read("96385074", "medium", "ocr")]))
    act = ctl.review("96385074", "96385075")
    assert act == Status("Número inválido: confira os dígitos.", "danger")
    assert [(r.code, r.confidence) for r in ctl.history.records] == [("96385074", "conferir")]


def test_review_confirms_in_place(ctl):
    ctl.start_batch()
    ctl.on_batch_result("a.jpg", ScanResult("ok", [read("7891000315507")]))
    ctl.on_batch_result("b.jpg", ScanResult("ok", [read("96385074", "medium", "ocr")]))
    act = ctl.review("96385074", "96385074")
    assert act == Copied("96385074", "GTIN conferido e copiado: 96385074")
    assert [(r.code, r.confidence) for r in ctl.history.records] == [("7891000315507", "high"), ("96385074", "medium")]
    assert ctl.copied == ["96385074"]


def test_batch_summary_reports_save_failure(ctl, monkeypatch):
    monkeypatch.setattr(ctl.history, "save", lambda: False)
    ctl.start_batch()
    ctl.on_batch_result("a.jpg", ScanResult("ok", [read("7891000315507")]))
    assert "histórico não foi salvo" in ctl.batch_summary().text


def test_batch_keeps_crop_for_review(ctl):
    r = Read(code="96385074", method="ocr", confidence="medium", box=(0, 0, 1, 1), crop_png=b"PNGDATA")
    ctl.start_batch()
    ctl.on_batch_result("b.jpg", ScanResult("ok", [r]))
    assert ctl.review_crop("96385074") == b"PNGDATA"
    assert ctl.review_crop("7891000315507") == b""


def test_copy_all_skips_unconfirmed(ctl):
    ctl.start_batch()
    ctl.on_batch_result("a.jpg", ScanResult("ok", [read("7891000315507")]))
    ctl.on_batch_result("b.jpg", ScanResult("ok", [read("96385074", "medium", "ocr")]))
    assert ctl.copy_all_codes() == (["7891000315507"], 1)


def test_cancelled_batch_summary_lists_skipped(ctl):
    ctl.start_batch()
    ctl.on_batch_result("a.jpg", ScanResult("ok", [read("7891000315507")]))
    ctl.cancel_batch(["b.jpg", "c.jpg"])
    s = ctl.batch_summary()
    assert s == Status("Importação interrompida (F9): 1 novo(s), 0 a conferir, 0 não lido(s). "
                       "2 não processado(s): b.jpg, c.jpg", "warning")


@pytest.fixture
def ctl_cat(tmp_path, monkeypatch):
    from gtin_capture.storage.catalog import Catalog, validate

    monkeypatch.setenv("GTIN_DATA_DIR", str(tmp_path))
    h = History()
    h.load()
    cat = Catalog()
    cat.load()
    cat.upsert(validate({"gtin": "036000291452", "descricao": "Arroz", "ncm": "10063021", "icms_cst": "20"})[0])
    copied = []
    c = Controller(h, Settings(), copied.append, catalog=cat)
    return c


def test_copied_carries_product(ctl_cat):
    act = ctl_cat.on_result("F8", ScanResult("ok", [read("0036000291452")]))
    assert isinstance(act, Copied) and act.product is not None and act.product.icms_cst == "20"
    assert act.text == "GTIN copiado: 0036000291452"


def test_not_registered_status(ctl_cat):
    act = ctl_cat.on_result("F8", ScanResult("ok", [read("7891000315507")]))
    assert act.product is None
    assert act.text == "GTIN copiado: 7891000315507 · sem impostos cadastrados"


def test_lookup(ctl_cat):
    assert ctl_cat.lookup("036000291452").descricao == "Arroz"
    assert ctl_cat.lookup("7891000315507") is None


def test_without_catalog_text_unchanged(ctl):
    act = ctl.on_result("F8", ScanResult("ok", [read("7891000315507")]))
    assert act.text == "GTIN copiado: 7891000315507" and act.product is None

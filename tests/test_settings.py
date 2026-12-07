import json
import logging

import pytest

from gtin_capture.storage import logsetup
from gtin_capture.storage.paths import atomic_write_text, data_dir
from gtin_capture.storage.settings import Settings, load_settings, save_settings


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("GTIN_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


def test_data_dir_override(_data):
    assert data_dir() == _data
    assert _data.is_dir()


def test_defaults_when_missing():
    s = load_settings()
    assert s == Settings(timeout_s=13, clipboard_text_capture=True, diagnostic_mode=False, test_save_dir="")


def test_roundtrip(_data):
    save_settings(Settings(timeout_s=20, clipboard_text_capture=False, diagnostic_mode=True, test_save_dir="C:/x"))
    assert load_settings() == Settings(20, False, True, "C:/x")
    assert (_data / "settings_v10.json").exists()


def test_unknown_and_missing_keys(_data):
    (_data).mkdir(parents=True, exist_ok=True)
    (_data / "settings_v10.json").write_text(json.dumps({"timeout_s": 9, "foo": 1}), encoding="utf-8")
    assert load_settings() == Settings(timeout_s=9)


def test_invalid_json_defaults(_data):
    (_data).mkdir(parents=True, exist_ok=True)
    (_data / "settings_v10.json").write_text("{nope", encoding="utf-8")
    assert load_settings() == Settings()


def test_atomic_write_keeps_bak(tmp_path):
    p = tmp_path / "f.json"
    atomic_write_text(p, "one")
    atomic_write_text(p, "two")
    assert p.read_text(encoding="utf-8") == "two"
    assert (tmp_path / "f.json.bak").read_text(encoding="utf-8") == "one"
    assert not (tmp_path / "f.json.tmp").exists()


def test_logging_to_rotating_file(_data):
    logsetup.setup_logging()
    logging.getLogger("gtin").info("teste de log")
    for h in logging.getLogger().handlers:
        h.flush()
    assert "teste de log" in (_data / "logs" / "gtin.log").read_text(encoding="utf-8")
    logsetup.teardown_logging()

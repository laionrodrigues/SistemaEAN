import csv

from PIL import Image

from gtin_capture.engine.types import Read, ScanResult
from tools.benchmark import run


def _dataset(tmp_path):
    rows = [
        {"file": "a.jpg", "gtin": "7891000315507", "format": "EAN13", "difficulty": "facil", "decoys": 0, "upside_down": 0},
        {"file": "b.jpg", "gtin": "96385074", "format": "EAN8", "difficulty": "medio", "decoys": 1, "upside_down": 0},
        {"file": "c.jpg", "gtin": "036000291452", "format": "UPCA", "difficulty": "dificil", "decoys": 0, "upside_down": 0},
    ]
    for r in rows:
        Image.new("RGB", (10, 10), "white").save(tmp_path / r["file"])
    with open(tmp_path / "labels.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return tmp_path


def test_benchmark_counts_string_scanner(tmp_path):
    answers = {0: "7891000315507", 1: "7891000315507", 2: None}
    calls = iter(range(3))
    report = run(_dataset(tmp_path), lambda img: answers[next(calls)])
    assert report["total"]["correct_high"] == 1
    assert report["total"]["wrong_high"] == 1
    assert report["total"]["not_found"] == 1
    assert set(report["by_difficulty"]) == {"facil", "medio", "dificil"}
    assert report["by_difficulty"]["dificil"]["not_found"] == 1


def test_benchmark_counts_scanresult(tmp_path):
    def read(code, conf):
        return Read(code=code, method="barcode", confidence=conf, box=(0, 0, 1, 1), crop_png=b"")

    results = iter([
        ScanResult(status="ok", reads=[read("7891000315507", "medium")], elapsed=0.1),
        ScanResult(status="ambiguous", reads=[read("96385074", "high"), read("7891000315507", "high")], elapsed=0.1),
        ScanResult(status="ok", reads=[read("0036000291452", "high")], elapsed=0.1),
    ])
    report = run(_dataset(tmp_path), lambda img: next(results))
    assert report["total"]["correct_medium"] == 1
    assert report["total"]["ambiguous"] == 1
    assert report["total"]["correct_high"] == 1  # mesma forma normalizada em 14 dígitos
    assert "elapsed_mean" in report and "hardware" in report


def test_emit_survives_cp1252_console(tmp_path, monkeypatch):
    import io
    import sys

    from tools.benchmark import emit

    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252"))
    out = tmp_path / "r.md"
    emit("a.jpg: esperado → lido", out)
    assert out.read_text(encoding="utf-8") == "a.jpg: esperado → lido"


def test_run_parallel_matches_serial(tmp_path):
    from tools.benchmark import run_engine

    ds = _dataset(tmp_path)
    serial = run_engine(ds, "fake", jobs=1)
    parallel = run_engine(ds, "fake", jobs=2)
    assert serial["total"] == parallel["total"]

import csv

import numpy as np
import zxingcpp

from gtin_capture.engine.gtin import is_valid_gtin
from tools.barcode_render import render_barcode
from tools.make_synthetic import make_dataset


def test_render_decodes_clean():
    cases = [
        ("7891000315507", "EAN13"),
        ("96385074", "EAN8"),
        ("036000291452", "UPCA"),
        ("17891000315504", "ITF14"),
    ]
    for code, fmt in cases:
        res = zxingcpp.read_barcodes(np.asarray(render_barcode(code, fmt)))
        assert any(r.text.lstrip("0") == code.lstrip("0") for r in res), (code, fmt, [r.text for r in res])


def test_dataset_labels(tmp_path):
    make_dataset(tmp_path, n=20, seed=1)
    with open(tmp_path / "labels.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 20
    assert all((tmp_path / r["file"]).exists() for r in rows)
    assert all(r["gtin"] == "" or is_valid_gtin(r["gtin"]) for r in rows)


def test_dataset_deterministic(tmp_path):
    make_dataset(tmp_path / "a", n=5, seed=7)
    make_dataset(tmp_path / "b", n=5, seed=7)
    assert (tmp_path / "a/labels.csv").read_text() == (tmp_path / "b/labels.csv").read_text()

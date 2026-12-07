import csv
import os
import time

from PIL import Image

from gtin_capture.storage.testset import cleanup_diagnostic, save_diagnostic, save_for_test


def test_save_for_test_appends_labels(tmp_path):
    img = Image.new("RGB", (64, 48), "white")
    save_for_test(tmp_path, img, "7891000315507")
    save_for_test(tmp_path, img, "")
    with open(tmp_path / "labels.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["gtin"] for r in rows] == ["7891000315507", ""]
    assert all(r["difficulty"] == "real" for r in rows)
    assert all((tmp_path / r["file"]).exists() for r in rows)
    assert rows[0]["file"] != rows[1]["file"]


def test_diagnostic_cleanup_keeps_recent(tmp_path):
    img = Image.new("RGB", (20, 20), "white")
    old = save_diagnostic(tmp_path, img)
    new = save_diagnostic(tmp_path, img)
    eight_days = time.time() - 8 * 86400
    os.utime(old, (eight_days, eight_days))
    cleanup_diagnostic(tmp_path, days=7)
    assert not old.exists() and new.exists()


def test_same_timestamp_does_not_overwrite(tmp_path, monkeypatch):
    from gtin_capture.storage import testset

    monkeypatch.setattr(testset, "_stamp", lambda: "20261207-120000-000000")
    img = Image.new("RGB", (20, 20), "white")
    a, b = save_diagnostic(tmp_path, img), save_diagnostic(tmp_path, img)
    c, d = save_for_test(tmp_path, img, ""), save_for_test(tmp_path, img, "")
    assert a != b and c != d
    assert all(p.exists() for p in (a, b, c, d))

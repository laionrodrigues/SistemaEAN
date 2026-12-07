import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_disable_power_throttling_succeeds():
    from gtin_capture.platform.power import disable_power_throttling

    assert disable_power_throttling() is True


def test_ocr_engine_uses_limited_threads():
    from gtin_capture.engine.ocr import OCR_THREADS

    assert 1 <= OCR_THREADS <= 4

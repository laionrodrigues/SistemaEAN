import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw

from gtin_capture.engine import ocr
from tools.barcode_render import _font, render_barcode

pytestmark = pytest.mark.ocr
NEVER = lambda: False  # noqa: E731
MP = 3  # module_px usado no render


def _label(code="7891000315507", erase=0.6, decoy=None, pad_right=0, text=True, upside_down=False):
    bc = render_barcode(code, "EAN13", module_px=MP, with_text=text)
    w, h = bc.size
    bar_top, bar_h = MP * 2, max(40, int(w * 0.45))
    x1, x2 = 11 * MP, w - 11 * MP
    canvas = Image.new("RGB", (w + pad_right, h + 60), "white")
    canvas.paste(bc, (0, 30))
    d = ImageDraw.Draw(canvas)
    if erase:
        d.rectangle([x1, 30 + bar_top, x2, 30 + bar_top + int(bar_h * erase)], fill="white")
        # mantém um resto de barras para a faixa ser localizável
    if decoy:
        d.text((w + 20, 30 + bar_top + bar_h - 10), decoy, fill="black", font=_font(40))
    box = (x1, 30 + bar_top, x2, 30 + bar_top + bar_h)
    arr = cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)
    if upside_down:
        arr = cv2.rotate(arr, cv2.ROTATE_180)
        H, W = arr.shape[:2]
        box = (W - box[2], H - box[3], W - box[0], H - box[1])
    return arr, box


def test_reads_digits_below_bars():
    arr, box = _label()
    assert ocr.ocr_band(arr, box, NEVER) == "7891000315507"


def test_reads_digits_when_upside_down():
    arr, box = _label(upside_down=True)
    assert ocr.ocr_band(arr, box, NEVER) == "7891000315507"


def test_ignores_decoy_outside_band():
    arr, box = _label(decoy="7896004000015", pad_right=420)
    assert ocr.ocr_band(arr, box, NEVER) == "7891000315507"


def test_decoy_only_is_rejected():
    arr, box = _label(text=False, decoy="7896004000015", pad_right=420)
    assert ocr.ocr_band(arr, box, NEVER) is None


def test_short_text_rejected():
    bc = render_barcode("7891000315507", "EAN13", module_px=MP, with_text=False)
    w, h = bc.size
    canvas = Image.new("RGB", (w, h + 80), "white")
    canvas.paste(bc, (0, 0))
    ImageDraw.Draw(canvas).text((w // 3, h + 5), "R$ 12,90", fill="black", font=_font(44))
    arr = cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)
    box = (11 * MP, MP * 2, w - 11 * MP, MP * 2 + max(40, int(w * 0.45)))
    assert ocr.ocr_band(arr, box, NEVER) is None


def test_cancel_returns_none():
    arr, box = _label()
    assert ocr.ocr_band(arr, box, lambda: True) is None

import queue
import sys

import pytest
from PIL import Image

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

from gtin_capture.platform import clipboard  # noqa: E402
from gtin_capture.platform.hotkeys import VK_F8, HotkeyManager  # noqa: E402
from gtin_capture.platform.screen import monitor_at  # noqa: E402

LEFT = {"left": -1920, "top": 0, "width": 1920, "height": 1080}
MAIN = {"left": 0, "top": 0, "width": 2560, "height": 1440}
ABOVE = {"left": 0, "top": -1080, "width": 1920, "height": 1080}


def test_monitor_negative_coords():
    assert monitor_at([MAIN, LEFT, ABOVE], -500, 300) == LEFT
    assert monitor_at([MAIN, LEFT, ABOVE], 100, -20) == ABOVE
    assert monitor_at([MAIN, LEFT, ABOVE], 100, 100) == MAIN


def test_monitor_fallback_first():
    assert monitor_at([MAIN, LEFT], 99999, 99999) == MAIN


@pytest.fixture
def saved_clipboard():
    before = clipboard.get_clipboard_text()
    yield
    if before is not None:
        clipboard.set_clipboard_text(before)


def test_clipboard_text_roundtrip(saved_clipboard):
    clipboard.set_clipboard_text("7891000315507")
    assert clipboard.get_clipboard_text() == "7891000315507"


def test_clipboard_image_none_when_text(saved_clipboard):
    clipboard.set_clipboard_text("só texto")
    assert clipboard.get_clipboard_image() is None


def test_clipboard_file_list(tmp_path, monkeypatch):
    png = tmp_path / "foto.png"
    Image.new("RGB", (40, 30), "red").save(png)
    monkeypatch.setattr(clipboard, "_grab", lambda: [str(tmp_path / "a.txt"), str(png)])
    img = clipboard.get_clipboard_image()
    assert img is not None and img.size == (40, 30)


def test_clipboard_grab_error_returns_none(monkeypatch):
    def boom():
        raise OSError("clipboard ocupado")

    monkeypatch.setattr(clipboard, "_grab", boom)
    assert clipboard.get_clipboard_image() is None


class _FakeUser32:
    def RegisterHotKey(self, *args):
        return 0


def test_hotkey_conflict_message():
    m = HotkeyManager(queue.Queue())
    m._user32 = _FakeUser32()
    m._last_error = lambda: 1409
    assert m._register(2, 0, VK_F8, "F8") == "F8 já está registrado por outro programa ou por outra instância do GTIN Capture."


def test_hotkey_other_error_message():
    m = HotkeyManager(queue.Queue())
    m._user32 = _FakeUser32()
    m._last_error = lambda: 5
    assert m._register(2, 0, VK_F8, "F8") == "Não foi possível registrar F8 (erro do Windows 5)."


def test_sequence_number_changes_on_copy(saved_clipboard):
    before = clipboard.sequence_number()
    clipboard.set_clipboard_text("7891000315507")
    assert clipboard.sequence_number() != before


def test_open_failure_is_logged(monkeypatch, caplog):
    class Busy:
        def __getattr__(self, name):
            return getattr(clipboard._user32_real, name)

        def OpenClipboard(self, hwnd):
            return 0

        def GetOpenClipboardWindow(self):
            return 0

    monkeypatch.setattr(clipboard, "_user32_real", clipboard._user32, raising=False)
    monkeypatch.setattr(clipboard, "_user32", Busy())
    monkeypatch.setattr(clipboard.time, "sleep", lambda s: None)
    with caplog.at_level("WARNING", logger="gtin.clipboard"):
        assert clipboard.get_clipboard_text() is None
    assert any("área de transferência" in r.message for r in caplog.records)


def test_clipboard_file_too_large_is_reported(tmp_path, monkeypatch):
    from gtin_capture.imageio import ImageTooLarge

    png = tmp_path / "enorme.png"
    Image.new("RGB", (300, 300), "red").save(png)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    monkeypatch.setattr(clipboard, "_grab", lambda: [str(png)])
    with pytest.raises(ImageTooLarge):
        clipboard.get_clipboard_image()


def test_clipboard_image_keeps_exif_rotation(tmp_path, monkeypatch):
    p = tmp_path / "celular.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (400, 200), "white").save(p, "JPEG", exif=exif.tobytes())
    monkeypatch.setattr(clipboard, "_grab", lambda: [str(p)])
    assert clipboard.get_clipboard_image().size == (200, 400)


def test_dialog_centered_on_left_monitor():
    from gtin_capture.platform.screen import place_dialog

    left = (-1920, 0, 0, 1040)  # área útil do monitor à esquerda
    assert place_dialog(left, (-500, 300), (400, 200)) == (-700, 200)


def test_dialog_kept_inside_monitor_edges():
    from gtin_capture.platform.screen import place_dialog

    main = (0, 0, 1920, 1040)
    assert place_dialog(main, (10, 10), (400, 200)) == (0, 0)
    assert place_dialog(main, (1910, 1030), (400, 200)) == (1520, 840)


def test_work_area_at_pointer_is_real_monitor():
    from gtin_capture.platform.screen import pointer_position, work_area_at

    x, y = pointer_position()
    l, t, r, b = work_area_at(x, y)
    assert l <= x <= r and t <= y <= b and r - l > 100

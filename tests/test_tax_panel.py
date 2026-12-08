import tkinter as tk

import pytest

from gtin_capture.storage.catalog import validate
from gtin_capture.ui.tax_panel import TaxPanel
from gtin_capture.ui.tax_text import format_taxes


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("sem display")
    r.withdraw()
    yield r
    r.destroy()


def product(gtin, desc):
    p, errors = validate({"gtin": gtin, "descricao": desc, "ncm": "10063021", "icms_cst": "20",
                          "icms_aliquota": "19"})
    assert not errors
    return p


def test_panel_reuses_one_window_and_copies_current_product(root):
    copied = []
    panel = TaxPanel(root, copied.append, lambda p: None)
    a, b = product("7891000315507", "ARROZ"), product("7894900011517", "REFRIGERANTE")
    panel.show(a)
    first = panel.win
    panel.show(b)
    assert panel.win is first
    assert len([w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]) == 1
    assert panel.is_open()
    panel._copy()
    assert copied == [format_taxes(b).replace("\n", "\r\n")]
    assert "\r\n" in copied[0]
    panel.hide()
    assert not panel.is_open()
    panel.show(a)
    assert panel.win is first and panel.is_open()

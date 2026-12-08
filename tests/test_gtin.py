from gtin_capture.engine.gtin import (
    clean_clipboard_text,
    expand_upce,
    is_valid_gtin,
    normalize14,
)


def test_valid_lengths():
    assert is_valid_gtin("7891000315507")  # EAN-13
    assert is_valid_gtin("96385074")  # EAN-8
    assert is_valid_gtin("036000291452")  # UPC-A
    assert is_valid_gtin("17891000315504")  # GTIN-14


def test_invalid():
    for c in ["7891000315508", "1234567", "789100031550", "78910003155a7", "", "123456789012345"]:
        assert not is_valid_gtin(c), c


def test_normalize14():
    assert normalize14("036000291452") == "00036000291452"
    assert normalize14("036000291452") == normalize14("0036000291452")


def test_expand_upce():
    assert expand_upce("04252614") == "042100005264"
    assert expand_upce("24252614") is None


def test_clipboard_text():
    assert clean_clipboard_text(" 789.1000.315-507 ") == "7891000315507"
    assert clean_clipboard_text("Pedido 7891000315507 ok") is None
    assert clean_clipboard_text("7891000315508") is None


def test_clipboard_ignores_dotted_ncm():
    # NCM copiado do portal (ex.: 9638.50.74 passa no dígito do GTIN-8) não pode virar um GTIN-8 falso
    assert clean_clipboard_text("9638.50.74") is None
    assert clean_clipboard_text("9638.5074") == "96385074"

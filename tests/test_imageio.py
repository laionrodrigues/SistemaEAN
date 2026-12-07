import pytest
from PIL import Image

from gtin_capture.imageio import MAX_PIXELS, ImageTooLarge, load_image, normalize


def _jpeg_with_orientation(path, orientation):
    img = Image.new("RGB", (400, 200), "white")
    img.paste((255, 0, 0), (0, 0, 100, 200))  # faixa vermelha à esquerda
    exif = Image.Exif()
    exif[0x0112] = orientation
    img.save(path, "JPEG", exif=exif.tobytes())


def test_exif_rotation_is_applied(tmp_path):
    p = tmp_path / "celular.jpg"
    _jpeg_with_orientation(p, 6)  # foto de celular "deitada"
    img = load_image(p)
    assert img.size == (200, 400)
    assert img.mode == "RGB"


def test_normalize_applies_exif_of_in_memory_image(tmp_path):
    p = tmp_path / "celular.jpg"
    _jpeg_with_orientation(p, 8)
    with Image.open(p) as im:
        assert normalize(im).size == (200, 400)


def test_huge_image_is_reduced(tmp_path):
    p = tmp_path / "grande.png"
    Image.new("RGB", (9000, 6000), "white").save(p, compress_level=1)
    img = load_image(p)
    assert img.width * img.height <= MAX_PIXELS
    assert abs(img.width / img.height - 1.5) < 0.01


def test_huge_jpeg_uses_fast_draft(tmp_path):
    p = tmp_path / "grande.jpg"
    Image.new("RGB", (9000, 6000), "white").save(p, quality=50)
    img = load_image(p)
    assert img.width * img.height <= MAX_PIXELS


def test_decompression_bomb_is_reported(tmp_path, monkeypatch):
    p = tmp_path / "bomba.png"
    Image.new("RGB", (300, 300), "white").save(p)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    with pytest.raises(ImageTooLarge):
        load_image(p)

from io import BytesIO

import pytest
from memory_media import photos
from memory_media.synthetic import draw_photo
from PIL import Image


@pytest.mark.parametrize("size", [128, 320, 640])
def test_upright_bounded_preview(size):
    source = BytesIO()
    draw_photo(source, orientation=6)
    original = source.getvalue()
    with Image.open(BytesIO(photos.thumbnail(original, size))) as image:
        assert image.size == (round(2 * size / 3), size)
        assert image.format == "JPEG"
        assert not image.getexif()
    assert source.getvalue() == original


def test_small_transparent_png_and_corrupt_file():
    stream = BytesIO()
    Image.new("RGBA", (10, 5)).save(stream, "PNG")
    with Image.open(BytesIO(photos.thumbnail(stream.getvalue(), 320))) as image:
        assert image.size == (10, 5)
    with pytest.raises(ValueError):
        photos.thumbnail(b"corrupt", 128)

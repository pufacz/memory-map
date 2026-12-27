from io import BytesIO
from random import Random

import pytest
from memory_media.photos import (
    MAX_BYTES,
    CleanStorage,
    LocalStorage,
    clean,
    thumbnail,
)
from memory_media.synthetic import draw_photo
from PIL import Image, PngImagePlugin


def jpeg(orientation=1):
    stream = BytesIO()
    draw_photo(stream, "london", orientation)
    return stream.getvalue()


def picture(size, kind="JPEG", mode="RGB", **options):
    stream = BytesIO()
    Image.new(mode, size, "red").save(stream, kind, **options)
    return stream.getvalue()


def opened(data):
    image = Image.open(BytesIO(data))
    image.load()
    return image


def test_clean_removes_all_metadata():
    exif = opened(jpeg()).getexif()
    assert exif.get_ifd(34853)
    data = picture((40, 30), exif=exif, comment=b"secret", icc_profile=b"x" * 200)
    image = opened(clean(data))
    assert len(image.getexif()) == 0
    assert not {"exif", "xmp", "comment", "icc_profile"} & set(image.info)
    assert b"secret" not in clean(data)


def test_clean_removes_png_text():
    text = PngImagePlugin.PngInfo()
    text.add_text("Location", "secret place")
    data = clean(picture((40, 30), "PNG", pnginfo=text))
    assert b"secret place" not in data and opened(data).info == {}


def test_clean_turns_pixels_upright():
    assert opened(clean(jpeg(6))).size == (480, 720)
    assert opened(clean(jpeg(1))).size == (720, 480)


def test_clean_keeps_format_and_transparency():
    assert opened(clean(jpeg())).format == "JPEG"
    stream = BytesIO()
    Image.new("RGBA", (40, 30), (255, 0, 0, 90)).save(stream, "PNG")
    image = opened(clean(stream.getvalue()))
    assert image.format == "PNG" and image.convert("RGBA").getpixel((5, 5))[3] == 90


@pytest.mark.parametrize("mode, kind", [("P", "PNG"), ("L", "JPEG"), ("CMYK", "JPEG")])
def test_clean_accepts_other_colour_modes(mode, kind):
    source = Image.new("RGB", (40, 30), (200, 40, 40)).convert(mode)
    stream = BytesIO()
    source.save(stream, kind)
    image = opened(clean(stream.getvalue())).convert("RGB")
    expected = source.convert("RGB").getpixel((5, 5))
    assert all(abs(a - b) < 12 for a, b in zip(image.getpixel((5, 5)), expected))


def test_clean_limits_size():
    assert opened(clean(picture((6000, 4000)))).size == (2048, 1365)
    assert opened(clean(picture((300, 200)))).size == (300, 200)


def test_clean_storage_never_keeps_original(tmp_path):
    storage = CleanStorage(LocalStorage(tmp_path))
    data = jpeg(6)
    key = storage.put(data)
    files = [path.read_bytes() for path in tmp_path.iterdir()]
    assert len(files) == 1 and files[0] != data
    assert storage.read(key) == files[0] and len(opened(files[0]).getexif()) == 0
    storage.delete(key)
    assert list(tmp_path.iterdir()) == []


def test_a_large_cleaned_photo_still_gets_a_thumbnail():
    pixels = Random(1).randbytes(2048 * 2048 * 3)
    stream = BytesIO()
    Image.frombytes("RGB", (2048, 2048), pixels).quantize(128).save(stream, "PNG")
    data = clean(stream.getvalue())
    assert len(stream.getvalue()) < MAX_BYTES < len(data)
    assert opened(thumbnail(data, 320)).size == (320, 320)

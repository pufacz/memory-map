from io import BytesIO

import pytest
from memory_media.photos import MAX_BYTES, LocalStorage, validate
from memory_media.synthetic import PLACES, draw_photo
from PIL import Image


@pytest.mark.parametrize("place", PLACES)
def test_landmark(place, tmp_path):
    stream = BytesIO()
    draw_photo(stream, place)
    data = stream.getvalue()
    assert validate(data) == "image/jpeg"
    storage = LocalStorage(tmp_path)
    key = storage.put(data)
    with Image.open(BytesIO(storage.read(key))) as photo:
        exif = photo.getexif()
        gps = exif.get_ifd(34853)
        assert exif.get_ifd(34665)[36867] == "2025:05:17 12:00:00"

        def decimal(parts):
            return sum(float(n) / 60**i for i, n in enumerate(parts))

        assert decimal(gps[2]) == pytest.approx(PLACES[place][0])
        assert decimal(gps[4]) == pytest.approx(abs(PLACES[place][1]), abs=0.00001)
        assert gps[3] == ("W" if place == "london" else "E")
    storage.delete(key)
    assert not list(tmp_path.iterdir())


def test_limits_and_keys(tmp_path):
    with pytest.raises(ValueError):
        validate(b"x" * (MAX_BYTES + 1))
    with pytest.raises(ValueError):
        validate(b"corrupt")
    with pytest.raises(ValueError):
        LocalStorage(tmp_path).read("user-supplied-name")

from io import BytesIO
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

from PIL import Image, ImageOps

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 24_000_000


class StoragePort(Protocol):
    def put(self, data: bytes) -> str: ...
    def read(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    def __init__(self, directory: Path):
        self.directory = directory

    def _path(self, key: str) -> Path:
        name = UUID(key).hex
        path = self.directory / name
        if key != name or path.is_symlink():
            raise ValueError("Invalid storage key")
        return path

    def put(self, data: bytes) -> str:
        self.directory.mkdir(parents=True, exist_ok=True)
        key = uuid4().hex
        with self._path(key).open("xb") as file:
            file.write(data)
        return key

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


def uploaded(data: bytes) -> Image.Image:
    """Decode a new photo. A stored one can be larger, because it was saved again."""
    if len(data) > MAX_BYTES:
        raise ValueError("Image exceeds 8 MiB")
    return decoded(data)


def decoded(data: bytes) -> Image.Image:
    try:
        image = Image.open(BytesIO(data), formats=["JPEG", "PNG"])
        if image.width * image.height > MAX_PIXELS or getattr(
            image, "is_animated", False
        ):
            image.close()
            raise ValueError("Use a still photo up to 24 megapixels")
        image.load()
        return image
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Choose a valid JPEG or PNG") from exc


def validate(data: bytes) -> str:
    with uploaded(data) as image:
        return Image.MIME[image.format]


THUMBNAIL_SIZES = (128, 320, 640)


def thumbnail(data: bytes, size: int) -> bytes:
    """Create an upright JPEG from pixels only. Flatten transparency on white."""
    if size not in THUMBNAIL_SIZES:
        raise ValueError("Unsupported thumbnail size")
    with decoded(data) as image:
        ImageOps.exif_transpose(image, in_place=True)
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
        pixels = image.convert("RGBA")
        result = Image.new("RGB", image.size, "white")
        result.paste(pixels, mask=pixels.getchannel("A"))
        output = BytesIO()
        result.save(output, "JPEG", quality=86)
        return output.getvalue()


MAX_EDGE = 2048


def clean(data: bytes) -> bytes:
    """Save the upright pixels again, without EXIF, text or a colour profile.

    The size limit keeps later decoding cheap on a small server.
    """
    with uploaded(data) as image:
        kind = image.format
        mode = "RGBA" if kind == "PNG" and image.has_transparency_data else "RGB"
        pixels = image if image.mode == mode else image.convert(mode)
        pixels.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
        turn = image.getexif().get(274, 1)
        pixels.getexif()[274] = turn
        ImageOps.exif_transpose(pixels, in_place=True)
        result = Image.new(mode, pixels.size)
        result.paste(pixels)
        output = BytesIO()
        result.save(output, kind, quality=90)
        return output.getvalue()


class CleanStorage:
    """Store only cleaned photos, whatever storage is behind it."""

    def __init__(self, inner: StoragePort):
        self.inner = inner

    def put(self, data: bytes) -> str:
        return self.inner.put(clean(data))

    def read(self, key: str) -> bytes:
        return self.inner.read(key)

    def delete(self, key: str) -> None:
        self.inner.delete(key)

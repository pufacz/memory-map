from io import BytesIO
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

from PIL import Image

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


def validate(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError("Image exceeds 8 MiB")
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as image:
            if image.width * image.height > MAX_PIXELS or getattr(
                image, "is_animated", False
            ):
                raise ValueError("Use a still photo up to 24 megapixels")
            image.load()
            return Image.MIME[image.format]
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Choose a valid JPEG or PNG") from exc

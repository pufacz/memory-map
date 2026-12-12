"""From root run uv run --directory media python ../scripts/make_test_photos.py."""
from pathlib import Path

from memory_media.synthetic import PLACES, draw_photo

if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1] / "data" / "fixtures"
    folder.mkdir(parents=True, exist_ok=True)
    for name in PLACES:
        draw_photo(folder / f"{name}.jpg", name)
    draw_photo(folder / "rotated.jpg", orientation=6)
    print(folder)

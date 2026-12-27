"""Made-up entries for the public demo. No real people, trips or photos."""

from datetime import date
from io import BytesIO

from memory_media.photos import StoragePort
from memory_media.synthetic import draw_photo
from models import Memory
from sqlmodel import Session

ENTRIES = [
    ("Tower at dusk", "2025-03-08", 48.8584, 2.2945, ["city", "evening"],
     "Waited an hour for the lights. Worth every minute.", "paris"),
    ("Old town stairs", "2025-04-19", 52.2478, 21.0142, ["city", "spring"],
     "A violin somewhere behind the castle wall.", "warsaw"),
    ("Clock by the river", "2025-05-02", 51.5007, -0.1246, ["city", "rain"],
     "The umbrella gave up before we did.", "london"),
    ("Harbour ferry", "2025-06-14", -33.8523, 151.2108, ["sea", "summer"],
     "Best seat is outside, on the left.", "london"),
    ("Tram number 28", "2025-06-30", 38.7118, -9.1300, ["city", "summer"],
     "Every corner feels a little too tight.", None),
    ("Lantern street", "2025-07-21", 35.0037, 135.7751, ["evening", "summer"],
     "Paper lanterns, wet stones and very good noodles.", None),
    ("Above the clouds", "2025-08-05", 49.2323, 19.9817, ["mountains", "summer"],
     "Started at four in the morning. No regrets.", "warsaw"),
    ("Desert stars", "2025-09-12", 30.3285, 35.4444, ["evening"],
     "So quiet that the sand seemed loud.", None),
    ("First snow", "2025-11-23", 59.9139, 10.7522, ["winter", "city"],
     "Cinnamon buns are a kind of heating.", None),
    ("Lighthouse walk", "2025-12-27", 43.3859, -8.4065, ["sea", "winter"],
     "The wind did most of the talking.", "paris"),
]  # fmt: skip


def seed(engine, photos: StoragePort) -> None:
    with Session(engine) as db:
        for title, day, latitude, longitude, tags, notes, picture in ENTRIES:
            row = Memory(
                title=title,
                date=date.fromisoformat(day),
                latitude=latitude,
                longitude=longitude,
                tags=tags,
                notes=notes,
            )
            if picture:
                stream = BytesIO()
                draw_photo(stream, picture)
                row.photo_key = photos.put(stream.getvalue())
                row.photo_type = "image/jpeg"
            db.add(row)
        db.commit()

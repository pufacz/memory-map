from contextlib import asynccontextmanager
from pathlib import Path

from database import data_path, database_url, migrate
from fastapi import Depends, FastAPI, HTTPException, Query, Response, UploadFile
from memory_media.photos import (
    MAX_BYTES,
    THUMBNAIL_SIZES,
    LocalStorage,
    StoragePort,
    thumbnail,
    validate,
)
from models import Memory, MemoryInput, MemoryView
from ports import Clock, Geocoder, LocalClock, OfflineGeocoder
from sqlalchemy import func, update
from sqlmodel import Session, create_engine, select


def create_app(
    folder: Path | None = None,
    storage: StoragePort | None = None,
    clock: Clock = LocalClock(),
    geocoder: Geocoder = OfflineGeocoder(),
):
    folder = folder or data_path()
    photos = storage or LocalStorage(folder / "uploads")

    @asynccontextmanager
    async def lifespan(app):
        url = database_url(folder)
        migrate(url)
        app.state.engine = create_engine(url, connect_args={"check_same_thread": False})
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="Memory Map", lifespan=lifespan)
    app.state.geocoder = geocoder

    def session():
        with Session(app.state.engine) as db:
            yield db

    def find(memory_id: int, db: Session = Depends(session)):
        row = db.get(Memory, memory_id)
        if row is None:
            raise HTTPException(404, "Memory not found")
        return row

    @app.get("/today")
    def today():
        return {"date": clock.today()}

    @app.post("/memories", status_code=201)
    def create(body: MemoryInput, db: Session = Depends(session)) -> MemoryView:
        row = Memory.model_validate(body)
        db.add(row)
        db.commit()
        db.refresh(row)
        return MemoryView.of(row)

    @app.get("/memories")
    def memories(
        page: int = Query(1, ge=1),
        limit: int = Query(100, ge=1, le=500),
        tag: str | None = Query(None, description="Exact tag, ignoring case"),
        db: Session = Depends(session),
    ) -> list[MemoryView]:
        """One-based pages, newest first with descending ID breaking date ties."""
        offset = (page - 1) * limit
        query = select(Memory).order_by(Memory.date.desc(), Memory.id.desc())
        if tag is not None:
            tags = func.json_each(Memory.tags).table_valued("value")
            query = query.where(
                select(tags.c.value).where(tags.c.value == tag.strip().lower()).exists()
            )
        return [
            MemoryView.of(row) for row in db.exec(query.offset(offset).limit(limit))
        ]

    @app.get("/memories/near")
    def near(
        latitude: float = Query(ge=-90, le=90),
        longitude: float = Query(ge=-180, le=180),
        radius: float = Query(0.1, gt=0, le=10),
        db: Session = Depends(session),
    ) -> list[MemoryView]:
        """Return memories within an inclusive radius in decimal degrees."""
        x = Memory.latitude - latitude
        y = Memory.longitude - longitude
        return [
            MemoryView.of(row)
            for row in db.exec(select(Memory).where(x * x + y * y <= radius**2))
        ]

    @app.get("/memories/{memory_id}")
    def detail(row: Memory = Depends(find)) -> MemoryView:
        return MemoryView.of(row)

    @app.delete("/memories/{memory_id}", status_code=204)
    def remove(row: Memory = Depends(find), db: Session = Depends(session)) -> None:
        key = row.photo_key
        db.delete(row)
        db.commit()
        if key:
            photos.delete(key)

    @app.post("/memories/{memory_id}/photo", status_code=201)
    def attach(
        file: UploadFile, row: Memory = Depends(find), db: Session = Depends(session)
    ) -> MemoryView:
        if row.photo_key:
            raise HTTPException(409, "This memory already has a photo")
        data = file.file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Image exceeds 8 MiB")
        try:
            mime = validate(data)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        key = photos.put(data)
        try:
            result = db.execute(
                update(Memory)
                .where(Memory.id == row.id, Memory.photo_key.is_(None))
                .values(photo_key=key, photo_type=mime)
            )
            if result.rowcount != 1:
                raise HTTPException(409, "This memory already has a photo")
            db.commit()
        except Exception:
            photos.delete(key)
            raise
        db.refresh(row)
        return MemoryView.of(row)

    def read_photo(row: Memory) -> bytes:
        if not row.photo_key:
            raise HTTPException(404, "No photo")
        try:
            return photos.read(row.photo_key)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(404, "Photo unavailable") from exc

    @app.get("/memories/{memory_id}/photo/thumbnail/{size}")
    def preview(size: int, row: Memory = Depends(find)):
        """Fit an upright JPEG within 128, 320 or 640 pixels without enlarging it."""
        if size not in THUMBNAIL_SIZES:
            raise HTTPException(422, "Unsupported thumbnail size")
        try:
            data = thumbnail(read_photo(row), size)
        except ValueError as exc:
            raise HTTPException(422, "Invalid source photo") from exc
        return Response(
            data, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"}
        )

    @app.get("/memories/{memory_id}/photo")
    def photo(row: Memory = Depends(find)):
        data = read_photo(row)
        return Response(
            data,
            media_type=row.photo_type,
            headers={"X-Content-Type-Options": "nosniff"},
        )

    return app


app = create_app()

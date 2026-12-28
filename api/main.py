import hashlib
import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

from auth import GitHubLogin, Login, protect
from database import data_path, database_url, migrate
from demo import seed
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import JSONResponse
from memory_media.photos import (
    MAX_BYTES,
    THUMBNAIL_SIZES,
    CleanStorage,
    LocalStorage,
    StoragePort,
    thumbnail,
    validate,
)
from models import Memory, MemoryEdit, MemoryInput, MemoryView
from ports import Clock, Geocoder, LocalClock, OfflineGeocoder
from settings import Settings, load_settings
from snapshots import Keeper, SnapshotConflict, SnapshotStore, SnapshotUnavailable
from sqlalchemy import NullPool, func, update
from sqlmodel import Session, create_engine, select


def create_app(
    folder: Path | None = None,
    storage: StoragePort | None = None,
    clock: Clock = LocalClock(),
    geocoder: Geocoder = OfflineGeocoder(),
    snapshots: SnapshotStore | None = None,
    settings: Settings | None = None,
    login: Login | None = None,
):
    folder = folder or data_path()
    if settings:
        if not (storage and snapshots):
            raise ValueError("The public app needs lasting storage")
        storage = CleanStorage(storage)
    photos = storage or LocalStorage(folder / "uploads")
    keeper = Keeper(folder / "memories.db", snapshots) if snapshots else None
    # One write at a time, from the first statement until the copy is stored.
    writing = Lock()
    # One decoded photo at a time, because the container has little memory.
    drawing = Lock()

    @asynccontextmanager
    async def lifespan(app):
        url = database_url(folder)
        if keeper:
            # Only the stored version counts, not a file left by an earlier start.
            keeper.database.unlink(missing_ok=True)
        restored = keeper.restore() if keeper else True
        migrate(url)
        # No pool: a waiting request keeps its connection, so a pool can run out.
        app.state.engine = create_engine(
            url, connect_args={"check_same_thread": False}, poolclass=NullPool
        )
        if not restored:
            seed(app.state.engine, photos)
            try:
                keeper.save()
            except SnapshotConflict:
                pass  # Another copy was first, and its version is loaded now.
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="Memory Map", lifespan=lifespan)
    app.state.geocoder = geocoder
    if settings:
        protect(app, settings, login or GitHubLogin(settings))

    @app.exception_handler(SnapshotUnavailable)
    def unavailable(request, error):
        text = "It is not clear if this was saved. Reload before you try again."
        if request.method == "GET":
            text = "Storage is not available. Try again."
        return JSONResponse({"detail": text}, 503)

    @app.exception_handler(SnapshotConflict)
    def conflict(request, error):
        return JSONResponse(
            {"detail": "The journal changed elsewhere. Try again."}, 409
        )

    def commit(db: Session):
        """Commit, and answer only after the lasting copy is stored too."""
        db.commit()
        if keeper:
            keeper.save()

    def session():
        with Session(app.state.engine) as db:
            yield db

    def find(memory_id: int, db: Session = Depends(session)):
        row = db.get(Memory, memory_id)
        if row is None:
            raise HTTPException(404, "Memory not found")
        return row

    @app.get("/health")
    async def health():
        # Async, so that it answers even when every worker thread is busy.
        return {"commit": os.getenv("MEMORY_COMMIT") or "local"}

    @app.get("/today")
    def today():
        return {"date": clock.today()}

    @app.post("/memories", status_code=201)
    def create(body: MemoryInput, db: Session = Depends(session)) -> MemoryView:
        row = Memory.model_validate(body)
        with writing:
            db.add(row)
            commit(db)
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

    # POST, because the cross-site rules in auth.py allow no PATCH or PUT.
    @app.post("/memories/{memory_id}")
    def edit(
        memory_id: int, body: MemoryEdit, db: Session = Depends(session)
    ) -> MemoryView:
        with writing:
            row = find(memory_id, db)
            row.sqlmodel_update(body.model_dump(exclude_unset=True))
            commit(db)
            db.refresh(row)
            return MemoryView.of(row)

    @app.delete("/memories/{memory_id}", status_code=204)
    def remove(memory_id: int, db: Session = Depends(session)) -> None:
        with writing:
            row = find(memory_id, db)
            key = row.photo_key
            db.delete(row)
            commit(db)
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
        with drawing:
            try:
                mime = validate(data)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            key = photos.put(data)
        try:
            with writing:
                result = db.execute(
                    update(Memory)
                    .where(Memory.id == row.id, Memory.photo_key.is_(None))
                    .values(photo_key=key, photo_type=mime)
                )
                if result.rowcount != 1:
                    raise HTTPException(409, "This memory already has a photo")
                commit(db)
                db.refresh(row)
                return MemoryView.of(row)
        except SnapshotUnavailable:
            # The save can have arrived without an answer. Then the photo is needed.
            raise
        except Exception:
            photos.delete(key)
            raise

    def read_photo(row: Memory) -> bytes:
        if not row.photo_key:
            raise HTTPException(404, "No photo")
        try:
            return photos.read(row.photo_key)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(404, "Photo unavailable") from exc

    def picture(request: Request, row: Memory, kind: str, make, mime: str):
        headers = {"X-Content-Type-Options": "nosniff"}
        if settings and row.photo_key:
            # An ID can be used again after a delete, so browsers must always ask.
            name = f"{row.photo_key}/{kind}".encode()
            tag = f'"{hashlib.sha256(name).hexdigest()[:32]}"'
            headers |= {"Cache-Control": "no-cache", "ETag": tag}
            if tag in request.headers.get("if-none-match", ""):
                return Response(status_code=304, headers=headers)
        return Response(make(), media_type=mime, headers=headers)

    @app.get("/memories/{memory_id}/photo/thumbnail/{size}")
    def preview(size: int, request: Request, row: Memory = Depends(find)):
        """Fit an upright JPEG within 128, 320 or 640 pixels without enlarging it."""
        if size not in THUMBNAIL_SIZES:
            raise HTTPException(422, "Unsupported thumbnail size")

        def make():
            with drawing:
                return thumbnail(read_photo(row), size)

        try:
            return picture(request, row, str(size), make, "image/jpeg")
        except ValueError as exc:
            raise HTTPException(422, "Invalid source photo") from exc

    @app.get("/memories/{memory_id}/photo")
    def photo(request: Request, row: Memory = Depends(find)):
        return picture(request, row, "full", lambda: read_photo(row), row.photo_type)

    return app


def from_environment() -> FastAPI:
    settings = load_settings(os.environ)
    if not settings:
        return create_app()
    from cloud import BlobSnapshots, BlobStorage, connect

    container = connect(settings.storage_url)
    return create_app(
        storage=BlobStorage(container),
        snapshots=BlobSnapshots(container),
        settings=settings,
    )


app = from_environment()

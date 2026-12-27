"""Keep a copy of the SQLite file in storage that outlives the container."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Protocol


class SnapshotConflict(Exception):
    """Another copy of the API stored a newer version."""


class SnapshotUnavailable(Exception):
    """Storage did not answer. It is unknown whether a save arrived."""


class SnapshotStore(Protocol):
    def load(self) -> bytes | None:
        """Return the stored file, or None only when nothing was ever stored."""

    def save(self, data: bytes) -> None:
        """Store the file, but only on top of the version this object last saw."""


class Keeper:
    def __init__(self, database: Path, store: SnapshotStore):
        self.database = database
        self.store = store
        self.last: bytes | None = None

    def restore(self) -> bool:
        """Load the stored version. Return False when there is none."""
        data = self.store.load()
        if data is None:
            return False
        self.write(data)
        self.last = data
        return True

    def save(self) -> None:
        """Store the local file. On failure, go back to the last stored version."""
        data = self.read()
        try:
            self.store.save(data)
        except SnapshotConflict:
            try:
                self.restore()
            except SnapshotUnavailable:
                self.undo()
            raise
        except SnapshotUnavailable:
            self.undo()
            raise
        self.last = data

    def undo(self) -> None:
        if self.last is not None:
            self.write(self.last)

    # SQLite's own backup gives a consistent copy, even while others are reading.
    def read(self) -> bytes:
        with (
            closing(sqlite3.connect(self.database)) as source,
            closing(sqlite3.connect(":memory:")) as copy,
        ):
            source.backup(copy)
            return copy.serialize()

    def write(self, data: bytes) -> None:
        with (
            closing(sqlite3.connect(":memory:")) as source,
            closing(sqlite3.connect(self.database)) as target,
        ):
            source.deserialize(data)
            source.backup(target)

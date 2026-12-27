from types import SimpleNamespace
from uuid import uuid4

import pytest
from azure.core import MatchConditions
from azure.core.exceptions import (
    HttpResponseError,
    ResourceExistsError,
    ResourceModifiedError,
    ResourceNotFoundError,
    ServiceRequestError,
)
from cloud import BlobSnapshots, BlobStorage
from snapshots import SnapshotConflict, SnapshotUnavailable


class FakeContainer:
    """Keeps blobs and follows the ETag rules of Blob Storage."""

    def __init__(self):
        self.blobs, self.count, self.error = {}, 0, None

    def get_blob_client(self, name):
        return FakeBlob(self, name)


class FakeBlob:
    def __init__(self, box, name):
        self.box, self.name = box, name

    def check(self):
        if self.box.error:
            raise self.box.error

    def upload_blob(self, data, overwrite=False, etag=None, match_condition=None):
        self.check()
        old = self.box.blobs.get(self.name)
        if old and not overwrite:
            raise ResourceExistsError
        if match_condition is MatchConditions.IfNotModified:
            if not old or old[1] != etag:
                raise ResourceModifiedError
        elif overwrite:
            raise AssertionError("an upload without a version check")
        self.box.count += 1
        self.box.blobs[self.name] = (data, str(self.box.count))
        return {"etag": str(self.box.count)}

    def download_blob(self):
        self.check()
        if self.name not in self.box.blobs:
            raise ResourceNotFoundError
        data, etag = self.box.blobs[self.name]
        properties = SimpleNamespace(etag=etag)
        return SimpleNamespace(readall=lambda: data, properties=properties)

    def delete_blob(self):
        self.check()
        if self.box.blobs.pop(self.name, None) is None:
            raise ResourceNotFoundError


@pytest.fixture()
def box():
    return FakeContainer()


def test_snapshots_follow_versions(box):
    first, second = BlobSnapshots(box), BlobSnapshots(box)
    assert first.load() is None and second.load() is None
    first.save(b"1")
    first.save(b"2")
    with pytest.raises(SnapshotConflict):
        second.save(b"x")
    assert second.load() == b"2"
    second.save(b"3")
    with pytest.raises(SnapshotConflict):
        first.save(b"y")
    assert list(box.blobs) == ["memories.db"] and box.blobs["memories.db"][0] == b"3"


@pytest.mark.parametrize("error", [ServiceRequestError("x"), HttpResponseError("x")])
def test_other_errors_mean_unavailable(box, error):
    box.error = error
    store, photos = BlobSnapshots(box), BlobStorage(box)
    key = uuid4().hex
    for call in (
        store.load,
        lambda: store.save(b"1"),
        lambda: photos.put(b"1"),
        lambda: photos.read(key),
    ):
        with pytest.raises(SnapshotUnavailable):
            call()
    photos.delete(key)


def test_photos(box):
    photos = BlobStorage(box)
    key = photos.put(b"data")
    assert list(box.blobs) == [f"photos/{key}"] and photos.read(key) == b"data"
    photos.delete(key)
    photos.delete(key)
    with pytest.raises(FileNotFoundError):
        photos.read(key)


@pytest.mark.parametrize("key", ["", "../memories.db", "A" * 32, "x" * 32])
def test_photo_keys_are_checked(box, key):
    with pytest.raises(ValueError):
        BlobStorage(box).read(key)
    with pytest.raises(ValueError):
        BlobStorage(box).delete(key)


def lose_answer(box):
    """Store the file but lose the answer. The Azure library then tries again."""
    real = FakeBlob.upload_blob

    def upload(blob, *args, **options):
        real(blob, *args, **options)
        return real(blob, *args, **options)

    return upload


@pytest.mark.parametrize("first", [True, False])
def test_lost_answer_is_still_a_save(box, monkeypatch, first):
    store = BlobSnapshots(box)
    if not first:
        store.save(b"0")
    with monkeypatch.context() as patch:
        patch.setattr(FakeBlob, "upload_blob", lose_answer(box))
        store.save(b"1")
    assert box.blobs["memories.db"][0] == b"1"
    store.save(b"2")
    assert box.blobs["memories.db"][0] == b"2"

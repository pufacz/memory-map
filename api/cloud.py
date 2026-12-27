"""Azure Blob Storage behind the snapshot store and the photo storage port."""

import logging
import re
from contextlib import contextmanager
from uuid import uuid4

from azure.core import MatchConditions
from azure.core.exceptions import (
    AzureError,
    ResourceExistsError,
    ResourceModifiedError,
    ResourceNotFoundError,
)
from azure.identity import DefaultAzureCredential
from azure.storage.blob import ContainerClient
from snapshots import SnapshotConflict, SnapshotUnavailable

DATABASE = "memories.db"
KEY = re.compile(r"[0-9a-f]{32}")
log = logging.getLogger(__name__)


def connect(url: str) -> ContainerClient:
    # Short limits, so that the owner soon gets an answer when storage is down.
    return ContainerClient.from_container_url(
        url,
        credential=DefaultAzureCredential(),
        connection_timeout=5,
        read_timeout=10,
        retry_total=1,
    )


@contextmanager
def available():
    try:
        yield
    except AzureError as error:
        log.warning("Storage error: %s", type(error).__name__)
        raise SnapshotUnavailable from error


class BlobSnapshots:
    def __init__(self, container: ContainerClient):
        self.blob = container.get_blob_client(DATABASE)
        self.etag: str | None = None

    def load(self) -> bytes | None:
        with available():
            try:
                stream = self.blob.download_blob()
                data = stream.readall()
            except ResourceNotFoundError:
                self.etag = None
                return None
        self.etag = stream.properties.etag
        return data

    def save(self, data: bytes) -> None:
        options = {"overwrite": False}
        if self.etag:
            options = {
                "overwrite": True,
                "etag": self.etag,
                "match_condition": MatchConditions.IfNotModified,
            }
        with available():
            try:
                answer = self.blob.upload_blob(data, **options)
                self.etag = answer["etag"]
            except (ResourceExistsError, ResourceModifiedError) as error:
                # After a lost answer the library sends the file again. The second
                # try then meets the first one, and that is not a conflict.
                stream = self.blob.download_blob()
                if stream.readall() != data:
                    raise SnapshotConflict from error
                self.etag = stream.properties.etag


class BlobStorage:
    """The photo storage port."""

    def __init__(self, container: ContainerClient):
        self.container = container

    def blob(self, key: str):
        if not KEY.fullmatch(key):
            raise ValueError("Invalid storage key")
        return self.container.get_blob_client(f"photos/{key}")

    def put(self, data: bytes) -> str:
        key = uuid4().hex
        with available():
            self.blob(key).upload_blob(data)
        return key

    def read(self, key: str) -> bytes:
        blob = self.blob(key)
        with available():
            try:
                return blob.download_blob().readall()
            except ResourceNotFoundError as error:
                raise FileNotFoundError(key) from error

    def delete(self, key: str) -> None:
        """An unused file is harmless, so a failure must not stop the request."""
        blob = self.blob(key)
        try:
            blob.delete_blob()
        except ResourceNotFoundError:
            pass
        except AzureError as error:
            log.warning("Photo not removed: %s", type(error).__name__)

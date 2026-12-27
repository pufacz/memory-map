from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from main import create_app
from memory_media.synthetic import draw_photo

BODY = dict(title="Test", date="2025-05-04", latitude=52, longitude=21)


@pytest.fixture()
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        stream = BytesIO()
        draw_photo(stream)
        client.post("/memories", json=BODY)
        file = {"file": ("a.jpg", stream.getvalue())}
        assert client.post("/memories/1/photo", files=file).status_code == 201
        yield client


def test_delete_removes_entry_and_photo(client, tmp_path):
    answer = client.delete("/memories/1")
    assert answer.status_code == 204 and answer.content == b""
    for path in ("", "/photo", "/photo/thumbnail/128"):
        assert client.get("/memories/1" + path).status_code == 404
    assert client.get("/memories").json() == []
    assert list((tmp_path / "uploads").iterdir()) == []


def test_delete_unknown_is_404(client):
    answer = client.delete("/memories/9")
    assert answer.status_code == 404
    assert answer.json() == {"detail": "Memory not found"}
    assert len(client.get("/memories").json()) == 1


def test_missing_photo_file_does_not_block_delete(client, tmp_path):
    next((tmp_path / "uploads").iterdir()).unlink()
    assert client.delete("/memories/1").status_code == 204
    assert client.get("/memories").json() == []

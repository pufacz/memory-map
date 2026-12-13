from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from main import create_app
from memory_media.synthetic import draw_photo

BODY = dict(
    title=" Bridge ", notes="Sunset", date="2025-05-17", latitude=52.2, longitude=21
)


class FixedClock:
    def today(self):
        return date(2025, 5, 17)


@pytest.fixture()
def client(tmp_path):
    with TestClient(create_app(tmp_path, clock=FixedClock())) as browser:
        yield browser


def test_create_list_view_and_restart(client, tmp_path):
    assert client.get("/today").json()["date"] == BODY["date"]
    result = client.post("/memories", json=BODY)
    assert result.status_code == 201
    expected = dict(BODY, title="Bridge", id=1, has_photo=False, tags=[])
    assert result.json() == expected
    assert client.get("/memories").json() == [expected]
    with TestClient(create_app(tmp_path)) as other:
        assert other.get("/memories/1").json() == expected
        assert other.get("/memories/2").status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        dict(title=" "),
        dict(date="bad"),
        dict(latitude=91),
        dict(longitude=-181),
        dict(photo_key="override"),
    ],
)
def test_invalid_memory(client, changes):
    assert client.post("/memories", json=BODY | changes).status_code == 422


def test_single_photo(client):
    client.post("/memories", json=BODY)
    path = "/memories/1/photo"
    assert client.get(path).status_code == 404
    assert (
        client.post(
            path, files={"file": ("note.jpg", b"text", "image/jpeg")}
        ).status_code
        == 422
    )
    assert (
        client.post(path, files={"file": ("big", bytes(8 * 1024**2 + 1))}).status_code
        == 413
    )
    buffer = BytesIO()
    draw_photo(buffer)
    upload = {"file": ("example.jpg", buffer.getvalue(), "image/jpeg")}
    result = client.post(path, files=upload)
    assert result.status_code == 201 and result.json()["has_photo"]
    assert "photo_key" not in result.json()
    assert client.post(path, files=upload).status_code == 409
    assert client.get(path).content == buffer.getvalue()
    assert client.get(path + "/name").status_code == 404
    assert client.get("/memories/2/photo").status_code == 404

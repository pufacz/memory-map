from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from main import create_app
from memory_media.synthetic import draw_photo

BODY = dict(
    title="Test",
    date="2025-05-04",
    notes="Old notes.",
    tags=["sea"],
    latitude=52,
    longitude=21,
)
EDIT = dict(title="Better", date="2024-02-03", notes="New notes.", tags=["Sky"])
VALID = {"title": "Better", "date": "2024-02-03"}


@pytest.fixture()
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        stream = BytesIO()
        draw_photo(stream)
        client.post("/memories", json=BODY)
        file = {"file": ("a.jpg", stream.getvalue())}
        assert client.post("/memories/1/photo", files=file).status_code == 201
        yield client


def test_edit_changes_text_and_keeps_place_and_photo(client):
    before = client.get("/memories/1").json()
    photo = client.get("/memories/1/photo").content
    answer = client.post("/memories/1", json=EDIT)
    expected = {**before, **EDIT, "tags": ["sky"]}
    assert (answer.status_code, answer.json()) == (200, expected)
    assert client.get("/memories/1").json() == expected
    assert expected["has_photo"] is True
    assert client.get("/memories/1/photo").content == photo


@pytest.mark.parametrize(
    "body",
    [
        {**VALID, "title": "  "},
        {"date": "2024-02-03"},
        {"title": "Better"},
        {**VALID, "tags": ["x" * 33]},
        {**VALID, "unknown": 1},
        {**VALID, "latitude": 1},
    ],
)
def test_invalid_edit_changes_nothing(client, body):
    before = client.get("/memories").json()
    answer = client.post("/memories/1", json=body)
    assert answer.status_code == 422 and answer.json()["detail"]
    assert client.get("/memories").json() == before


def test_edit_unknown_is_404(client):
    before = client.get("/memories").json()
    answer = client.post("/memories/9", json=VALID)
    assert answer.status_code == 404
    assert answer.json() == {"detail": "Memory not found"}
    assert client.get("/memories").json() == before


def test_left_out_notes_and_tags_stay(client):
    answer = client.post("/memories/1", json=VALID).json()
    assert (answer["notes"], answer["tags"]) == ("Old notes.", ["sea"])


def test_empty_notes_and_tags_are_cleared(client):
    client.post("/memories/1", json={**VALID, "notes": "", "tags": []})
    answer = client.get("/memories/1").json()
    assert (answer["notes"], answer["tags"]) == ("", [])

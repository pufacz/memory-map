import sqlite3
from contextlib import closing

from alembic import command
from alembic.config import Config
from database import HERE, database_url
from fastapi.testclient import TestClient
from main import create_app


def test_normalized_tags_persist_and_filter_before_pagination(tmp_path):
    base = dict(title="Test", date="2025-05-05", latitude=52, longitude=21)
    with TestClient(create_app(tmp_path)) as client:
        for tags in [[" Sea ", "SEA", "Rock"], ["Seaside"], ["sea"], []]:
            assert (
                client.post("/memories", json={**base, "tags": tags}).status_code == 201
            )
        for invalid in [[" "], ["s" * 33], [1], "sea"]:
            assert (
                client.post("/memories", json={**base, "tags": invalid}).status_code
                == 422
            )
    with TestClient(create_app(tmp_path)) as client:
        assert client.get("/memories/1").json()["tags"] == ["sea", "rock"]
        result = client.get("/memories", params={"tag": "Sea", "limit": 1})
        assert [m["id"] for m in result.json()] == [3]
        assert len(client.get("/memories?tag=sea").json()) == 2
        assert client.get("/memories?tag=missing").json() == []
        assert client.get("/memories?tag=sea&limit=1&page=2").json()[0]["id"] == 1


def test_legacy_rows_survive_upgrade_downgrade_and_reupgrade(tmp_path):
    config = Config(str(HERE / "alembic.ini"))
    config.attributes["url"] = database_url(tmp_path)
    command.upgrade(config, "0001")
    with closing(sqlite3.connect(tmp_path / "memories.db")) as db:
        db.execute(
            "INSERT INTO memory(title,date,notes,latitude,longitude) "
            "VALUES ('Walk','2024-02-29','Original',52,21)"
        )
        db.commit()
    for _ in range(2):
        command.upgrade(config, "head")
        with TestClient(create_app(tmp_path)) as client:
            row = client.get("/memories/1").json()
            assert row["tags"] == [] and row["notes"] == "Original"
        command.downgrade(config, "0001")
    command.upgrade(config, "head")
    command.check(config)

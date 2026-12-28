from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from time import sleep

import main
import pytest
from fastapi.testclient import TestClient
from main import create_app
from memory_media.photos import LocalStorage
from memory_media.synthetic import draw_photo
from snapshots import SnapshotConflict, SnapshotUnavailable
from sqlalchemy import text

BODY = dict(title="Mine", date="2025-05-04", latitude=52, longitude=21)
FAILED = "It is not clear if this was saved. Reload before you try again."
MOVED = "The journal changed elsewhere. Try again."


class Shared:
    """The stored file. Each app gets its own view, as each container would."""

    def __init__(self):
        self.data, self.version = None, 0

    def view(self):
        return View(self)


class View:
    def __init__(self, shared):
        self.shared, self.seen, self.down = shared, 0, False

    def load(self):
        if self.down:
            raise SnapshotUnavailable
        self.seen = self.shared.version
        return self.shared.data

    def save(self, data):
        if self.down:
            raise SnapshotUnavailable
        if self.seen != self.shared.version:
            raise SnapshotConflict
        self.shared.data = data
        self.shared.version += 1
        self.seen = self.shared.version


@pytest.fixture()
def shared():
    return Shared()


@pytest.fixture()
def start(tmp_path, shared):
    """Start an app with an empty disk. Photos and the stored file are shared."""
    count = iter(range(100))

    def start(view=None):
        folder = tmp_path / f"disk{next(count)}"
        photos = LocalStorage(tmp_path / "photos")
        view = view or shared.view()
        client = TestClient(create_app(folder, photos, snapshots=view))
        client.view = view
        return client

    return start


def entries(client):
    return client.get("/memories?limit=500").json()


def photo():
    stream = BytesIO()
    draw_photo(stream)
    return {"file": ("a.jpg", stream.getvalue())}


def assert_photos_readable(client):
    for item in entries(client):
        if item["has_photo"]:
            assert client.get(f"/memories/{item['id']}/photo").status_code == 200


def test_entry_survives_a_new_container(start):
    with start() as client:
        created = client.post("/memories", json=BODY).json()
        url = f"/memories/{created['id']}"
        client.post(url + "/photo", files=photo())
    with start() as client:
        assert client.get(url).json() == {**created, "has_photo": True}
        assert client.get(url + "/photo").status_code == 200


def test_edit_survives_a_new_container(start):
    with start() as client:
        url = f"/memories/{client.post('/memories', json=BODY).json()['id']}"
        body = {"title": "Changed", "date": "2025-01-02", "tags": ["sea"]}
        edited = client.post(url, json=body).json()
    with start() as client:
        assert client.get(url).json() == edited
        assert edited["title"] == "Changed"


def test_first_start_seeds_demo(start):
    with start() as client:
        first = entries(client)
        assert len(first) == 10
        assert sum(item["has_photo"] for item in first) >= 3
        assert_photos_readable(client)
    with start() as client:
        assert entries(client) == first


def test_local_app_has_no_demo(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        assert entries(client) == []


def test_deleting_everything_stays_empty(start):
    with start() as client:
        for item in entries(client):
            assert client.delete(f"/memories/{item['id']}").status_code == 204
    with start() as client:
        assert entries(client) == []


def test_start_stops_when_storage_is_unreachable(start, shared):
    view = shared.view()
    view.down = True
    with pytest.raises(SnapshotUnavailable), start(view):
        pass
    assert shared.version == 0


@pytest.mark.parametrize("action", ["create", "attach", "edit", "delete"])
def test_failed_save_changes_nothing(start, action):
    with start() as client:
        url = f"/memories/{client.post('/memories', json=BODY).json()['id']}"
        before = entries(client)
        with_photo = next(item for item in before if item["has_photo"])
        client.view.down = True
        answer = {
            "create": lambda: client.post("/memories", json=BODY),
            "attach": lambda: client.post(url + "/photo", files=photo()),
            "edit": lambda: client.post(
                url, json={"title": "Changed", "date": "2025-01-02"}
            ),
            "delete": lambda: client.delete(f"/memories/{with_photo['id']}"),
        }[action]()
        assert (answer.status_code, answer.json()) == (503, {"detail": FAILED})
        assert entries(client) == before
        assert_photos_readable(client)
        client.view.down = False
        assert client.post("/memories", json=BODY).status_code == 201


def test_outdated_copy_loads_newer_version(start):
    with start() as old, start() as new:
        assert new.post("/memories", json={**BODY, "title": "New"}).status_code == 201
        answer = old.post("/memories", json={**BODY, "title": "Old"})
        assert (answer.status_code, answer.json()) == (409, {"detail": MOVED})
        assert "New" in [item["title"] for item in entries(old)]
        assert old.post("/memories", json={**BODY, "title": "Old"}).status_code == 201
    with start() as client:
        assert {"New", "Old"} <= {item["title"] for item in entries(client)}


def test_parallel_writes_are_both_kept(start):
    with start() as client:
        with ThreadPoolExecutor(8) as pool:
            codes = list(
                pool.map(
                    lambda n: (
                        client.post(
                            "/memories", json={**BODY, "title": f"T{n}"}
                        ).status_code
                    ),
                    range(8),
                )
            )
        assert codes == [201] * 8
    with start() as client:
        assert {f"T{n}" for n in range(8)} <= {i["title"] for i in entries(client)}


def test_deleting_twice_at_once_is_not_an_error(start):
    with start() as client:
        url = f"/memories/{entries(client)[0]['id']}"
        with ThreadPoolExecutor(4) as pool:
            codes = pool.map(lambda _: client.delete(url).status_code, range(4))
        assert sorted(codes) == [204, 404, 404, 404]


def test_unclear_photo_save_keeps_the_file(start, shared):
    """The answer can get lost after the file was stored. Then the photo is needed."""
    with start() as client:
        url = f"/memories/{client.post('/memories', json=BODY).json()['id']}/photo"
        view, real = client.view, client.view.save

        def lost_answer(data):
            real(data)
            raise SnapshotUnavailable

        view.save = lost_answer
        assert client.post(url, files=photo()).status_code == 503
    with start() as client:
        assert client.get(url).status_code == 200


def test_many_requests_can_use_the_database_at_once(start):
    """Requests wait for storage with an open connection. None may run out."""
    with start() as client:
        engine = client.app.state.engine
        with ThreadPoolExecutor(1) as pool:
            opening = pool.submit(lambda: [engine.connect() for _ in range(40)])
            connections = opening.result(timeout=5)
        for connection in connections:
            assert connection.execute(text("select 1")).scalar() == 1
            connection.close()


def test_only_one_photo_is_decoded_at_a_time(start, monkeypatch):
    """A decoded photo is large, and the container has little memory."""
    busy, most = 0, 0

    def slow(real):
        def call(*args):
            nonlocal busy, most
            busy += 1
            most = max(most, busy)
            sleep(0.02)
            try:
                return real(*args)
            finally:
                busy -= 1

        return call

    for name in ("thumbnail", "validate"):
        monkeypatch.setattr(main, name, slow(getattr(main, name)))
    with start() as client:
        made = [client.post("/memories", json=BODY).json()["id"] for _ in range(4)]
        item = next(i for i in entries(client) if i["has_photo"])
        preview = f"/memories/{item['id']}/photo/thumbnail/128"
        jobs = [lambda: client.get(preview)] * 8 + [
            lambda id=id: client.post(f"/memories/{id}/photo", files=photo())
            for id in made
        ]
        with ThreadPoolExecutor(12) as pool:
            codes = {job.result().status_code for job in [pool.submit(j) for j in jobs]}
    assert codes == {200, 201} and most == 1


def test_health_answers_while_all_workers_are_busy(start, monkeypatch):
    """Azure restarts an app that does not answer its health check."""
    release = Event()
    monkeypatch.setattr(main, "thumbnail", lambda *_: release.wait(20) and b"x")
    with start() as client:
        item = next(i for i in entries(client) if i["has_photo"])
        preview = f"/memories/{item['id']}/photo/thumbnail/128"
        with ThreadPoolExecutor(61) as pool:
            jobs = [pool.submit(client.get, preview) for _ in range(60)]
            sleep(1)
            try:
                health = pool.submit(client.get, "/health").result(timeout=5)
            finally:
                release.set()
            assert health.status_code == 200
            assert {job.result().status_code for job in jobs} == {200}

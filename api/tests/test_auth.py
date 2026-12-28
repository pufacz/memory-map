import base64
import hashlib
import logging
from datetime import UTC, datetime, timedelta
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from auth import issue
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from main import create_app
from memory_media.photos import LocalStorage
from memory_media.synthetic import draw_photo
from PIL import Image
from settings import load_settings
from snapshots import SnapshotConflict, SnapshotUnavailable
from test_settings import GOOD

SETTINGS = load_settings(GOOD)
SITE, ORIGIN = SETTINGS.site_url, SETTINGS.origin
BODY = dict(title="Mine", date="2025-05-04", latitude=52, longitude=21)


class Login:
    def __init__(self):
        self.user, self.calls = 42, []

    def user_id(self, code, verifier):
        self.calls.append((code, verifier))
        if isinstance(self.user, Exception):
            raise self.user
        return self.user


class Store:
    error = None

    def load(self):
        return None

    def save(self, data):
        if self.error:
            raise self.error


@pytest.fixture()
def login():
    return Login()


@pytest.fixture()
def store():
    return Store()


@pytest.fixture()
def client(tmp_path, login, store):
    app = create_app(
        tmp_path,
        LocalStorage(tmp_path / "photos"),
        snapshots=store,
        settings=SETTINGS,
        login=login,
    )
    with TestClient(app, base_url="https://api.test", follow_redirects=False) as client:
        yield client


def owner(**changes):
    return {"Authorization": "Bearer " + issue(SETTINGS, datetime.now(UTC)), **changes}


def forged(key=SETTINGS.signing_key, algorithm="HS256", **changes):
    claims = {
        "sub": "42",
        "aud": "memory-map-owner",
        "exp": datetime.now(UTC) + timedelta(hours=1),
        **changes,
    }
    claims = {name: value for name, value in claims.items() if value is not None}
    return "Bearer " + jwt.encode(claims, key, algorithm)


def routes(app):
    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods - {"GET", "HEAD", "OPTIONS"}:
                yield method, route.path.replace("{memory_id}", "1")


def test_every_write_route_needs_the_owner(client):
    before = client.get("/memories").json()
    found = list(routes(client.app))
    assert len(found) >= 3
    for method, path in [*found, ("PUT", "/memories/1"), ("POST", "/unknown")]:
        answer = client.request(method, path)
        assert answer.status_code == 401, (method, path)
        assert answer.json() == {"detail": "Sign in as the owner to change the journal"}
    assert client.get("/memories").json() == before


def test_owner_can_write(client):
    url = (
        f"/memories/{client.post('/memories', json=BODY, headers=owner()).json()['id']}"
    )
    assert client.delete(url, headers=owner()).status_code == 204


def test_only_the_owner_can_edit(client):
    before = client.get("/memories").json()
    url = f"/memories/{before[0]['id']}"
    body = {"title": "Changed", "date": "2025-01-02"}
    assert client.post(url, json=body).status_code == 401
    assert client.get("/memories").json() == before
    answer = client.post(url, json=body, headers=owner())
    assert (answer.status_code, answer.json()["title"]) == (200, "Changed")


@pytest.mark.parametrize(
    "header",
    [
        "",
        "Bearer ",
        "Bearer x.y.z",
        "Basic abc",
        issue(SETTINGS, datetime.now(UTC)),
        "Bearer " + issue(SETTINGS, datetime.now(UTC) - timedelta(hours=8, minutes=1)),
        "Bearer " + issue(SETTINGS, datetime.now(UTC))[:-4] + "AAAA",
        forged(key="z" * 40),
        forged(key="", algorithm="none"),
        forged(aud="other"),
        forged(aud=None),
        forged(exp=None),
        forged(sub="43"),
    ],
)
def test_bad_tokens(client, header):
    headers = {"Authorization": header}
    assert client.post("/memories", json=BODY, headers=headers).status_code == 401


def test_a_good_token_from_the_helper_works(client):
    headers = {"Authorization": forged()}
    assert client.post("/memories", json=BODY, headers=headers).status_code == 201


def test_token_lasts_eight_hours(client):
    almost = datetime.now(UTC) - timedelta(hours=7, minutes=59)
    headers = {"Authorization": "Bearer " + issue(SETTINGS, almost)}
    assert client.post("/memories", json=BODY, headers=headers).status_code == 201


def test_reading_is_public(client):
    item = next(i for i in client.get("/memories").json() if i["has_photo"])
    url = f"/memories/{item['id']}"
    for path in (url, url + "/photo", url + "/photo/thumbnail/320", "/today"):
        assert client.get(path).status_code == 200


def begin(client):
    answer = client.get("/auth/login")
    return answer, parse_qs(urlsplit(answer.headers["location"]).query)


def finish(client, **params):
    return client.get("/auth/callback", params=params)


def test_login_redirect(client):
    answer, query = begin(client)
    assert answer.status_code == 303
    assert answer.headers["location"].startswith(
        "https://github.com/login/oauth/authorize?"
    )
    assert query["client_id"] == ["client"]
    assert query["redirect_uri"] == ["https://api.test/auth/callback"]
    assert query["code_challenge_method"] == ["S256"] and "scope" not in query
    cookie = answer.headers["set-cookie"]
    assert cookie.startswith("__Host-login=")
    for part in ("Secure", "HttpOnly", "SameSite=lax", "Max-Age=600", "Path=/"):
        assert part in cookie
    assert begin(client)[1]["state"] != query["state"]


def test_owner_gets_token(client, login):
    _, query = begin(client)
    answer = finish(client, code="abc", state=query["state"][0])
    assert answer.status_code == 303
    location = answer.headers["location"]
    assert location.startswith(SITE + "#token=")
    headers = {"Authorization": "Bearer " + location.split("#token=")[1]}
    assert client.post("/memories", json=BODY, headers=headers).status_code == 201
    code, verifier = login.calls[0]
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    assert code == "abc" and query["code_challenge"] == [challenge]
    assert "Max-Age=0" in answer.headers["set-cookie"]
    assert answer.headers["cache-control"] == "no-store"
    assert answer.headers["referrer-policy"] == "no-referrer"
    # The same answer from GitHub cannot be used twice.
    again = finish(client, code="abc", state=query["state"][0])
    assert again.headers["location"] == SITE + "#signin=failed"


def test_other_user_gets_no_token(client, login):
    login.user = 43
    _, query = begin(client)
    answer = finish(client, code="abc", state=query["state"][0])
    assert answer.headers["location"] == SITE + "#signin=denied"


@pytest.mark.parametrize(
    "params", [{}, {"code": "abc"}, {"code": "abc", "state": "wrong"}, {"state": ""}]
)
def test_wrong_or_missing_state(client, login, params):
    begin(client)
    assert finish(client, **params).headers["location"] == SITE + "#signin=failed"
    assert login.calls == []


def test_callback_without_cookie(client, login):
    answer = finish(client, code="abc", state="")
    assert answer.headers["location"] == SITE + "#signin=failed" and not login.calls


def test_owner_can_cancel_at_github(client, login):
    _, query = begin(client)
    answer = finish(client, error="access_denied", state=query["state"][0])
    assert answer.headers["location"] == SITE + "#signin=failed" and not login.calls


def test_github_error(client, login, caplog):
    caplog.set_level(logging.DEBUG)
    login.user = RuntimeError("code-abc secret-value")
    _, query = begin(client)
    answer = finish(client, code="code-abc", state=query["state"][0])
    assert answer.headers["location"] == SITE + "#signin=failed"
    logged = "\n".join(r.getMessage() for r in caplog.records if r.name == "auth")
    assert "RuntimeError" in logged
    assert "code-abc" not in logged and "secret-value" not in logged


def test_redirect_ignores_request_input(client):
    headers = {"Host": "evil.test", "X-Forwarded-Host": "evil.test"}
    params = {"redirect_uri": "https://evil.test", "next": "https://evil.test"}
    answer = client.get("/auth/login", params=params, headers=headers)
    assert "evil" not in answer.headers["location"]
    answer = client.get("/auth/callback", params=params, headers=headers)
    assert answer.headers["location"] == SITE + "#signin=failed"


def test_errors_have_cors_headers(client, store):
    origin = {"Origin": ORIGIN}
    answers = [
        client.post("/memories", json=BODY, headers=origin),
        client.get("/memories/999", headers=origin),
    ]
    for store.error in (SnapshotConflict(), SnapshotUnavailable()):
        answers.append(client.post("/memories", json=BODY, headers=owner(**origin)))
    assert [answer.status_code for answer in answers] == [401, 404, 409, 503]
    for answer in answers:
        assert answer.headers["access-control-allow-origin"] == ORIGIN
        assert "access-control-allow-credentials" not in answer.headers


def test_preflight(client):
    def ask(origin):
        headers = {
            "Origin": origin,
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "authorization",
        }
        return client.options("/memories/1", headers=headers)

    assert ask(ORIGIN).status_code == 200
    assert "access-control-allow-origin" not in ask("https://evil.test").headers


def test_public_photos_are_cleaned_and_checked_for_changes(client):
    stream = BytesIO()
    draw_photo(stream, orientation=6)
    made = client.post("/memories", json=BODY, headers=owner()).json()
    url = f"/memories/{made['id']}/photo"
    file = {"file": ("a.jpg", stream.getvalue())}
    assert client.post(url, files=file, headers=owner()).status_code == 201
    answer = client.get(url)
    with Image.open(BytesIO(answer.content)) as image:
        assert image.size == (480, 720) and len(image.getexif()) == 0
    # IDs can be used again after a delete, so browsers must always ask.
    tags = set()
    for path in (url, url + "/thumbnail/320", url + "/thumbnail/128"):
        answer = client.get(path)
        assert answer.headers["cache-control"] == "no-cache"
        tag = answer.headers["etag"]
        tags.add(tag)
        same = client.get(path, headers={"If-None-Match": f"W/{tag}"})
        assert same.status_code == 304 and same.content == b""
    assert len(tags) == 3


def test_health(client, monkeypatch):
    assert client.get("/health").json() == {"commit": "local"}
    monkeypatch.setenv("MEMORY_COMMIT", "abc123")
    assert client.get("/health").json() == {"commit": "abc123"}


def test_local_mode_is_unchanged(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        assert client.post("/memories", json=BODY).status_code == 201
        assert client.get("/auth/login").status_code == 404
        headers = client.get("/memories", headers={"Origin": ORIGIN}).headers
        assert "access-control-allow-origin" not in headers


def test_public_app_needs_storage(tmp_path):
    with pytest.raises(ValueError, match="storage"):
        create_app(tmp_path, snapshots=Store(), settings=SETTINGS)

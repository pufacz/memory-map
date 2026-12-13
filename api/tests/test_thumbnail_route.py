from io import BytesIO

from fastapi.testclient import TestClient
from main import create_app
from memory_media.synthetic import draw_photo
from PIL import Image


def test_preview_preserves_original(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        url = "/memories/1/photo"
        path = url + "/thumbnail/128"
        assert client.get(path).status_code == 404
        client.post(
            "/memories",
            json=dict(title="Test", date="2025-05-04", latitude=52, longitude=21),
        )
        assert client.get(path).status_code == 404
        stream = BytesIO()
        draw_photo(stream)
        data = stream.getvalue()
        assert client.post(url, files={"file": ("a.jpg", data)}).status_code == 201
        preview = client.get(path)
        assert (
            preview.status_code == 200
            and preview.headers["content-type"] == "image/jpeg"
        )
        with Image.open(BytesIO(preview.content)) as image:
            assert image.size == (128, 85)
        assert client.get(url + "/thumbnail/32").status_code == 422
        assert client.get(url).content == data

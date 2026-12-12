from fastapi.testclient import TestClient
from main import create_app


def test_use_latitude_and_longitude_in_order(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        for lat, lon in [(52, 21), (21, 52), (52.5, 21)]:
            assert (
                client.post(
                    "/memories",
                    json=dict(
                        title="Point", date="2025-01-02", latitude=lat, longitude=lon
                    ),
                ).status_code
                == 201
            )

        def nearby(radius):
            response = client.get(
                "/memories/near", params=dict(latitude=52, longitude=21, radius=radius)
            )
            assert response.status_code == 200
            return {row["id"] for row in response.json()}

        assert nearby(0.1) == {1}
        assert nearby(0.5) == {1, 3}
        assert client.get("/memories/near?latitude=91&longitude=21").status_code == 422

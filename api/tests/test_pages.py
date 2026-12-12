from fastapi.testclient import TestClient
from main import create_app


def test_no_gap_across_date_ties(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        for i in range(5):
            item = dict(
                title=f"Point {i}", date="2025-01-02", latitude=52, longitude=21
            )
            assert client.post("/memories", json=item).status_code == 201

        def ids(page):
            response = client.get("/memories", params={"page": page, "limit": 2})
            return [row["id"] for row in response.json()]

        assert [ids(p) for p in range(1, 5)] == [[5, 4], [3, 2], [1], []]
        assert client.get("/memories?page=0").status_code == 422

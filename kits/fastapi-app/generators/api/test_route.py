from fastapi.testclient import TestClient


def test_answers_with_one(client: TestClient) -> None:
    # KIT-TODO: make one first, through its model, then ask for it.
    response = client.get("/api/{{name}}/1")
    assert response.status_code == 200
    assert response.json() == {"id": 1}


def test_a_missing_one_is_a_404(client: TestClient) -> None:
    response = client.get("/api/{{name}}/0")
    assert response.status_code == 404
    assert "detail" in response.json()

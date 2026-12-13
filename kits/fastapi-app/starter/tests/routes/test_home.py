from fastapi.testclient import TestClient


def test_links_to_the_notes(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert 'href="/notes"' in response.text

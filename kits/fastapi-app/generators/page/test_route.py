from fastapi.testclient import TestClient


def test_shows_the_page(client: TestClient) -> None:
    response = client.get("/{{name}}")
    assert response.status_code == 200
    # KIT-TODO: what the page should show, from data the test makes first.
    assert "<h1>{{name.title}}</h1>" in response.text

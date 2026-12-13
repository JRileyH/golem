from fastapi.testclient import TestClient


def test_says_it_is_up(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}


def test_a_missing_page_is_a_page(client: TestClient) -> None:
    response = client.get("/nowhere", headers={"Accept": "text/html"})
    assert response.status_code == 404
    assert "There's nothing here" in response.text


def test_refuses_a_change_from_another_site(client: TestClient) -> None:
    response = client.post(
        "/notes", data={"text": "x"}, headers={"Origin": "https://elsewhere.example"}
    )
    assert response.status_code == 403


def test_takes_a_change_from_its_own_pages(client: TestClient) -> None:
    response = client.post(
        "/notes",
        data={"text": "x"},
        headers={"Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_a_monitor_may_ask_with_head(client: TestClient) -> None:
    assert client.head("/healthz").status_code == 200


def test_only_this_site_may_frame_its_pages(client: TestClient) -> None:
    response = client.get("/")
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert response.headers["Content-Security-Policy"] == "frame-ancestors 'self'"


def test_refuses_a_body_over_the_limit(client: TestClient) -> None:
    response = client.post("/notes", content=b"x" * (21 * 1024 * 1024))
    assert response.status_code == 413

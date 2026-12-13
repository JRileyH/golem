from fastapi.testclient import TestClient


def test_shows_the_form(client: TestClient) -> None:
    response = client.get("/{{name}}")
    assert response.status_code == 200
    assert 'name="name"' in response.text


def test_refuses_it_with_each_error_beside_its_field(client: TestClient) -> None:
    response = client.post("/{{name}}", data={"name": ""})
    assert response.status_code == 422
    assert 'aria-invalid="true"' in response.text


def test_takes_it(client: TestClient) -> None:
    # KIT-TODO: send what a person would, then check what sending it did.
    response = client.post("/{{name}}", data={"name": "Sam"}, follow_redirects=False)
    assert response.status_code == 303


def test_htmx_gets_the_form_back_sent(client: TestClient) -> None:
    response = client.post("/{{name}}", data={"name": "Sam"}, headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert "Sent." in response.text

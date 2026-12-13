from fastapi.testclient import TestClient

# KIT-TODO: what a {{name.words}} needs, beside its name, as its form sends it.
GIVEN = {"name": "First"}
HTMX = {"HX-Request": "true"}


def add(client: TestClient, **changes: str) -> str:
    response = client.post("/{{plural}}", data={**GIVEN, **changes}, follow_redirects=False)
    assert response.status_code == 303
    page = client.get("/{{plural}}").text
    return page.split('href="/{{plural}}/', 1)[1].split('"', 1)[0]


def test_lists_them(client: TestClient) -> None:
    add(client, name="First")
    assert "First" in client.get("/{{plural}}").text


def test_htmx_adds_one_and_gets_the_list_back(client: TestClient) -> None:
    response = client.post("/{{plural}}", data=GIVEN, headers=HTMX)
    assert response.status_code == 200
    assert response.text.lstrip().startswith('<section id="{{plural}}">')


def test_refuses_one_with_each_error_beside_its_field(client: TestClient) -> None:
    response = client.post("/{{plural}}", data={**GIVEN, "name": ""})
    assert response.status_code == 422
    assert 'aria-invalid="true"' in response.text


def test_shows_edits_and_deletes_one(client: TestClient) -> None:
    item_id = add(client)
    assert client.get(f"/{{plural}}/{item_id}").status_code == 200
    saved = client.post(f"/{{plural}}/{item_id}/edit", data={**GIVEN, "name": "Changed"})
    assert "Changed" in saved.text
    client.post(f"/{{plural}}/{item_id}/delete")
    assert client.get(f"/{{plural}}/{item_id}").status_code == 404


def test_a_missing_one_is_a_404(client: TestClient) -> None:
    assert client.get("/{{plural}}/999").status_code == 404

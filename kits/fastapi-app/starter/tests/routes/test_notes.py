from fastapi.testclient import TestClient

HTMX = {"HX-Request": "true"}


def test_lists_notes(client: TestClient) -> None:
    client.post("/notes", data={"text": "Buy milk"})
    assert "Buy milk" in client.get("/notes").text


def test_adds_a_note_and_goes_back_to_the_list(client: TestClient) -> None:
    response = client.post("/notes", data={"text": "Buy milk"}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/notes"


def test_an_empty_note_is_refused_beside_its_field(client: TestClient) -> None:
    response = client.post("/notes", data={"text": "   "})
    assert response.status_code == 422
    assert 'aria-invalid="true"' in response.text
    assert "No notes yet." in response.text


def test_htmx_gets_only_the_notes_back(client: TestClient) -> None:
    response = client.post("/notes", data={"text": "Buy milk"}, headers=HTMX)
    assert response.status_code == 200
    assert response.text.lstrip().startswith('<section id="notes">')
    assert "Buy milk" in response.text


def test_htmx_gets_its_errors_with_a_200_to_swap_in(client: TestClient) -> None:
    response = client.post("/notes", data={"text": ""}, headers=HTMX)
    assert response.status_code == 200
    assert 'aria-invalid="true"' in response.text

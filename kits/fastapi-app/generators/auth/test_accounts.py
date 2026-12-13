from fastapi.testclient import TestClient

SAM = {"email": "sam@example.com", "password": "a long password"}


def test_signs_up_and_is_signed_in(client: TestClient) -> None:
    response = client.post("/signup", data=SAM, follow_redirects=False)
    assert response.status_code == 303
    assert "session" in response.cookies


def test_refuses_an_email_that_has_an_account(client: TestClient) -> None:
    client.post("/signup", data=SAM)
    response = client.post("/signup", data=SAM)
    assert response.status_code == 422
    assert "sign in instead" in response.text


def test_signs_in_with_the_right_password_only(client: TestClient) -> None:
    client.post("/signup", data=SAM)
    client.cookies.clear()
    wrong = client.post("/signin", data={**SAM, "password": "not it at all"})
    assert wrong.status_code == 422
    assert "don&#39;t match an account" in wrong.text
    right = client.post("/signin", data=SAM, follow_redirects=False)
    assert right.status_code == 303
    assert "session" in right.cookies


def test_signs_out(client: TestClient) -> None:
    client.post("/signup", data=SAM)
    response = client.post("/signout", follow_redirects=False)
    assert response.status_code == 303
    assert 'session=""' in response.headers["set-cookie"]


def test_over_https_the_cookie_is_this_sites_alone(client: TestClient) -> None:
    response = client.post("https://testserver/signup", data=SAM, follow_redirects=False)
    assert "__Host-session" in response.cookies
    assert "Secure" in response.headers["set-cookie"]


def test_too_many_wrong_passwords_and_the_account_waits(client: TestClient) -> None:
    client.post("/signup", data=SAM)
    client.cookies.clear()
    for _ in range(10):
        client.post("/signin", data={**SAM, "password": "not it at all"})
    response = client.post("/signin", data=SAM)
    assert response.status_code == 429
    assert "try again" in response.text

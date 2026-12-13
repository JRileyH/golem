# Accounts

People sign up with an email and a password, sign in and out, and each sees only their own
things. `golem kit add auth` writes the parts (users and sessions, their tables and models,
scrypt passwords, the cookie, the sign-up, sign-in and sign-out pages, their tests); this is
how to wire them in. What it does for safety (hashing two at a time, `__Host-` cookies,
ten wrong passwords and a wait, `HX-Redirect` for htmx) is in the stack card's "Safety".

## 1. Its migration

```sh
bin/db-migration accounts
```

## 2. Who's signed in, in the layout

`current_user` (app/auth/current.py) keeps who's signed in in `request.state.user` for the
layout. Give it to every page router, so every page knows:

```python
from fastapi import APIRouter, Depends

from app.auth.current import current_user

router = APIRouter(include_in_schema=False, dependencies=[Depends(current_user)])
```

and show it in `app/templates/layout.html`'s nav (a router without it shows "Sign in"):

```html
    <nav>
      <a href="{{ path('gadgets') }}">Gadgets</a>
      {% if request.state.user %}
        <span class="muted">{{ request.state.user.email }}</span>
        <form method="post" action="{{ path('signout') }}">
          <button class="button button-quiet" type="submit">Sign out</button>
        </form>
      {% else %}
        <a href="{{ path('signin') }}">Sign in</a>
      {% endif %}
    </nav>
```

## 3. Someone's own things

Each thing that's someone's has its owner as a column, and every model function takes
whose it is and finds only theirs: someone else's is "not there", a 404, never a 403 that
says it exists.

```python
owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
```

```python
def _theirs(session: Session, owner_id: int, id_: int) -> GadgetRow | None:
    row = session.get(GadgetRow, id_)
    return row if row is not None and row.owner_id == owner_id else None
```

```python
def get(session: Session, owner_id: int, id_: int) -> Gadget | None:
    row = _theirs(session, owner_id, id_)
    return None if row is None else Gadget.model_validate(row)


def create(session: Session, owner_id: int, new: NewGadget) -> Gadget:
    row = GadgetRow(owner_id=owner_id, **new.model_dump())
    session.add(row)
    session.commit()
    return Gadget.model_validate(row)
```

The routes take `user: SignedIn`, which sends anyone not signed in to `/signin`, and pass
`user.id` on:

```python
@router.get("/gadgets/{item_id}", name="gadget")
def show(request: Request, session: DbSession, user: SignedIn, item_id: int) -> HTMLResponse:
    item = gadgets.get(session, user.id, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return web.render(request, "gadgets/show.html", {"item": item})
```

Then `bin/db-migration <many> owners`: a column added to a table with rows needs a
`server_default` or to allow None; a new app's first migration has no rows yet.

## 4. Tests, signed in

A fixture in `tests/conftest.py` signs the client up; a model's tests make an owner:

```python
"""Fixtures for this app's tests beyond the kit's (tests/support/: `db`, `client`, `site_url`)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import users


@pytest.fixture
def sam(client: TestClient) -> TestClient:
    """The client, signed up and signed in as Sam."""
    response = client.post(
        "/signup", data={"email": "sam@example.com", "password": "a long password"}
    )
    assert response.status_code == 200
    return client


@pytest.fixture
def owner(db: Session) -> users.User:
    """Someone who owns things, for models' tests."""
    made = users.create(db, users.SignUp(email="owner@example.com", password="a long password"))
    assert made is not None
    return made
```

and test that someone else's is a 404, and that someone not signed in is sent to sign in:

```python
def test_someone_elses_is_a_404(sam: TestClient) -> None:
    item_id = add(sam)
    sam.post("/signout")
    sam.post("/signup", data={"email": "other@example.com", "password": "a long password"})
    assert sam.get(f"/gadgets/{item_id}").status_code == 404


def test_a_gadgets_sheet_is_a_pdf(sam: TestClient) -> None:
    item_id = add(sam, "Lamp")
    response = sam.get(f"/gadgets/{item_id}/sheet.pdf")
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
```

```python
def test_sends_someone_not_signed_in_to_sign_in(client: TestClient) -> None:
    response = client.get("/gadgets", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/signin"


def test_htmx_not_signed_in_is_sent_to_sign_in_whole(client: TestClient) -> None:
    response = client.post("/gadgets", data={"name": "x"}, headers=HTMX, follow_redirects=False)
    assert response.status_code == 401
    assert response.headers["HX-Redirect"] == "/signin"
```

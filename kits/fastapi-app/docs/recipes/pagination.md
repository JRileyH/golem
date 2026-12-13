# Pagination

A long list a page at a time, newest first, with a "More" link that htmx swaps for the next
page's rows (and that works as a plain link without it).

## The page, in app/lib/

```python
"""A page of a long list: its items, which page it is, and whether there's another after it."""

from pydantic import BaseModel


class Page[T](BaseModel):
    items: list[T]
    number: int
    more: bool
```

## The model asks for one more than a page

```python
def listed(session: Session, owner_id: int, number: int = 1, size: int = 20) -> Page[Gadget]:
    """Their gadgets, newest first, `size` to a page: page `number` (from 1)."""
    newest = (GadgetRow.created_at.desc(), GadgetRow.id.desc())
    query = select(GadgetRow).where(GadgetRow.owner_id == owner_id).order_by(*newest)
    rows = list(session.scalars(query.offset((number - 1) * size).limit(size + 1)))
    items = [Gadget.model_validate(row) for row in rows[:size]]
    return Page(items=items, number=number, more=len(rows) > size)
```

## The route takes `?page=`, and gives htmx only the rows

```python
from typing import Annotated

from fastapi import Query


@router.get("/gadgets", name="gadgets")
def index(
    request: Request, session: DbSession, user: SignedIn, page: Annotated[int, Query(ge=1)] = 1
) -> HTMLResponse:
    context = {"page": gadgets.listed(session, user.id, page), "form": {}, "errors": {}}
    return web.render(request, "gadgets/index.html", context, part="gadgets/_rows.html")
```

`render` gives the whole page to a browser going back to it (htmx's history restore) and
says `Vary: HX-Request`, so a cache keeps the page and its rows apart. `?page=0` is the
error page, a 400.

## The rows are their own part, ending with "More"

`_list.html` has `<ul class="stack">{% include "gadgets/_rows.html" %}</ul>`, and the rows:

```html
{% from "ui/card.html" import card %}
{% for item in page.items %}
  <li>{% call card() %}<a href="{{ path('gadget', item_id=item.id) }}">{{ item.name }}</a>{% endcall %}</li>
{% endfor %}
{% if page.more %}
  {% set next = path('gadgets') ~ "?page=" ~ (page.number + 1) %}
  <li><a href="{{ next }}" hx-get="{{ next }}" hx-target="closest li" hx-swap="outerHTML">More</a></li>
{% endif %}
```

## Its test

```python
def test_pages_through_a_long_list(sam: TestClient) -> None:
    for n in range(21):
        add(sam, f"Gadget {n}")
    assert "?page=2" in sam.get("/gadgets").text
    more = sam.get("/gadgets?page=2", headers=HTMX)
    assert more.text.lstrip().startswith("<li>")
    assert "Gadget 0" in more.text
    assert "?page=3" not in more.text
```

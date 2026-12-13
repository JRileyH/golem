from pydantic import BaseModel
from starlette.requests import Request

from app import web


class Picks(BaseModel):
    name: str
    tags: list[str]


def test_a_field_sent_more_than_once_keeps_every_value() -> None:
    fields = web.Fields({"name": "x", "tags": "b"})
    fields.lists = {"name": ["x"], "tags": ["a", "b"]}
    assert web.check(Picks, fields) == (Picks(name="x", tags=["a", "b"]), {})
    assert web.check(Picks, {"name": "x"}) == (Picks(name="x", tags=[]), {})


def _asking(**headers: str) -> Request:
    raw = [(k.lower().replace("_", "-").encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "method": "GET", "path": "/", "headers": raw})


def test_only_htmx_asking_for_a_part_gets_one() -> None:
    assert web.is_htmx(_asking(HX_Request="true"))
    assert not web.is_htmx(_asking(HX_Request="true", HX_Boosted="true"))
    assert not web.is_htmx(_asking(HX_Request="true", HX_History_Restore_Request="true"))
    assert not web.is_htmx(_asking())

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db.engine import DbSession

router = APIRouter(prefix="/api/{{name}}", tags=["{{name}}"])


class {{name.pascal}}Out(BaseModel):
    # KIT-TODO: what the endpoint answers with (or answer with the model's own pydantic model).
    id: int


@router.get("/{item_id}")
def get_one(item_id: int, session: DbSession) -> {{name.pascal}}Out:
    # KIT-TODO: load it through a model (things.get(session, item_id)), and 404 if there's none.
    if item_id < 1:
        raise HTTPException(status_code=404, detail="There's none with that id.")
    return {{name.pascal}}Out(id=item_id)

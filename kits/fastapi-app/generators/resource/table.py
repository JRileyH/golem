from datetime import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, now


class {{name.pascal}}Row(Base):
    __tablename__ = "{{plural.snake}}"

    id: Mapped[int] = mapped_column(primary_key=True)
    # KIT-TODO: its columns. One added later, to a table with rows, needs a server_default or None.
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=now)

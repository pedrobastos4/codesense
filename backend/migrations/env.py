from __future__ import annotations

from alembic import context

import app.models  # noqa: F401  registra as tabelas no metadata
from app.core.database import Base, engine
from app.models.entities import UtcDateTime

target_metadata = Base.metadata


def render_item(kind: str, item: object, _context) -> str | bool:
    """As migrações não dependem de tipos da aplicação, que podem mudar depois."""
    return "sa.DateTime(timezone=True)" if kind == "type" and isinstance(item, UtcDateTime) else False


if context.is_offline_mode():
    context.configure(url=str(engine.url), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, compare_type=True,
            render_item=render_item,
            render_as_batch=connection.dialect.name == "sqlite",
        )  # fmt: skip
        with context.begin_transaction():
            context.run_migrations()

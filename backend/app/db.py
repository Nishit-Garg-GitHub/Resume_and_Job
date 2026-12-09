from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None):
    url = url or settings.database_url
    kw = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
    return create_engine(url, future=True, **kw)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db(eng=None) -> None:
    from . import models  # noqa: F401  (register tables)

    Base.metadata.create_all(eng or engine)
    _add_missing_columns(eng or engine)


def _add_missing_columns(eng) -> None:
    """create_all doesn't alter existing tables: add columns introduced after a database was created."""
    from sqlalchemy import inspect, text

    have = {c["name"] for c in inspect(eng).get_columns("app_user")}
    with eng.begin() as conn:
        if "resume_links" not in have:
            conn.execute(text("ALTER TABLE app_user ADD COLUMN resume_links JSON DEFAULT '[]'"))


def get_session() -> Iterator[Session]:
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()

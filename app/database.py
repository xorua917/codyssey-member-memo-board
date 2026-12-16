"""SQLite configuration and request-scoped SQLAlchemy sessions."""
from collections.abc import Iterator
from datetime import datetime, timezone
from os import environ
from pathlib import Path

from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def default_database_path() -> Path:
    return Path(environ.get("MEMBER_MEMO_DB", str(Path(__file__).resolve().parents[1] / "member_memo.db")))


def utc_now() -> datetime:
    """Use a consistent UTC clock for SQLite's timezone-naive columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.engine = create_engine(
            URL.create("sqlite", database=str(path)),
            connect_args={"check_same_thread": False},
        )
        event.listen(self.engine, "connect", self.enable_foreign_keys)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    @staticmethod
    def enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
        finally:
            cursor.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(self.engine)


def get_session(request: Request) -> Iterator[Session]:
    database = request.app.state.database
    with database.sessions() as session:
        yield session

"""Named boards are initialized once and read from SQLite."""
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.models.board import Board

DEFAULT_BOARDS = (
    {"slug": "study", "title": "학습 노트"},
    {"slug": "ideas", "title": "아이디어"},
)


class BoardRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def all(self) -> list[Board]:
        return list(self.session.scalars(select(Board).order_by(Board.id)))

    def by_slug(self, slug: str) -> Board | None:
        return self.session.scalar(select(Board).where(Board.slug == slug))

    def ensure_defaults(self) -> None:
        statement = insert(Board).values(DEFAULT_BOARDS).on_conflict_do_nothing(index_elements=[Board.slug])
        self.session.execute(statement)
        self.session.commit()

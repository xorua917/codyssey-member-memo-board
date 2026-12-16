"""Read visible memos with their relationships and persist changes."""
from datetime import datetime

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.board import Board
from app.models.memo import Memo


class MemoRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self, member_id: int, *, title: str = "", board: str = "", mine: bool = False,
             limit: int | None = None) -> list[Memo]:
        owner = Memo.author_id == member_id
        statement = (
            select(Memo)
            .options(joinedload(Memo.author), joinedload(Memo.board))
            .where(owner if mine else or_(owner, Memo.state == "shared"))
            .order_by(Memo.updated_at.desc(), Memo.id.desc())
        )
        if title:
            statement = statement.where(Memo.title.contains(title, autoescape=True))
        if board:
            statement = statement.join(Memo.board).where(Board.slug == board)
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.scalars(statement))

    def get(self, memo_id: int) -> Memo | None:
        # The primary key is a positive SQLite signed 64-bit integer.
        if not 0 < memo_id < 2**63:
            return None
        return self.session.get(Memo, memo_id, options=(joinedload(Memo.author), joinedload(Memo.board)))

    def save(self, memo: Memo) -> Memo:
        self.session.add(memo)
        self.session.commit()
        return memo

    def delete(self, memo: Memo) -> None:
        self.session.delete(memo)
        self.session.commit()

    def transition(self, memo_id: int, member_id: int, expected: str, new_state: str,
                   now: datetime) -> bool:
        changed = self.session.execute(
            update(Memo)
            .where(Memo.id == memo_id, Memo.author_id == member_id, Memo.state == expected)
            .values(state=new_state, updated_at=now)
        )
        self.session.commit()
        return changed.rowcount == 1

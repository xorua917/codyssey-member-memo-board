"""Account lookup and unique registration through the ORM."""
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.models.member import Member


class MemberRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_username(self, username: str) -> Member | None:
        return self.session.scalar(select(Member).where(Member.username == username))

    def create(self, username: str, display_name: str, password_hash: str) -> bool:
        statement = (
            insert(Member)
            .values(username=username, display_name=display_name, password_hash=password_hash)
            .on_conflict_do_nothing(index_elements=[Member.username])
        )
        result = self.session.execute(statement)
        self.session.commit()
        return result.rowcount == 1

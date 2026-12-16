"""Persistence for valid, expired and revoked browser sessions."""
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models.browser_session import BrowserSession


class BrowserSessionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def active(self, digest: str, now: datetime) -> BrowserSession | None:
        return self.session.scalar(
            select(BrowserSession)
            .options(joinedload(BrowserSession.member))
            .where(BrowserSession.token_digest == digest, BrowserSession.expires_at > now)
        )

    def replace(self, record: BrowserSession, now: datetime, previous: str | None) -> bool:
        if previous is not None:
            removed = self.session.execute(
                delete(BrowserSession).where(
                    BrowserSession.token_digest == previous, BrowserSession.expires_at > now
                )
            )
            if removed.rowcount != 1:
                self.session.rollback()
                return False
        self.session.execute(delete(BrowserSession).where(BrowserSession.expires_at <= now))
        self.session.add(record)
        self.session.commit()
        return True

    def revoke(self, digest: str) -> None:
        self.session.execute(delete(BrowserSession).where(BrowserSession.token_digest == digest))
        self.session.commit()

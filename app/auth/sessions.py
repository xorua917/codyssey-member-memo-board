"""Issue, rotate, and validate server-side browser sessions."""
from datetime import timedelta
from hashlib import sha256
from hmac import compare_digest
from secrets import token_urlsafe
from typing import Annotated

from fastapi import Depends, Form, Request, Response
from sqlalchemy.orm import Session

from app.database import get_session, utc_now
from app.models.browser_session import BrowserSession
from app.models.member import Member
from app.problems import FormExpired, SignInRequired
from app.repositories.browser_sessions import BrowserSessionRepository

COOKIE = "member_memo_session"
GUEST_LIFETIME = 30 * 60
MEMBER_LIFETIME = 8 * 60 * 60
DatabaseSession = Annotated[Session, Depends(get_session)]


def read_browser_session(request: Request, session: DatabaseSession) -> BrowserSession | None:
    cookie = request.cookies.get(COOKIE, "")
    active = None
    if len(cookie) == 43 and cookie.isascii():
        digest = sha256(cookie.encode("ascii")).hexdigest()
        active = BrowserSessionRepository(session).active(digest, utc_now())
    request.state.browser_session = active
    return active


CurrentBrowser = Annotated[BrowserSession | None, Depends(read_browser_session)]


def require_member(active: CurrentBrowser) -> Member:
    if active is None or active.member is None:
        raise SignInRequired
    return active.member


SignedInMember = Annotated[Member, Depends(require_member)]


def verify_form(active: CurrentBrowser, csrf_token: Annotated[str, Form()] = "") -> None:
    if active is None or not csrf_token.isascii() or not compare_digest(csrf_token, active.csrf_token):
        raise FormExpired


def issue_session(session: Session, *, member_id: int | None = None,
                  previous: BrowserSession | None = None) -> tuple[BrowserSession, str, int]:
    token = token_urlsafe(32)
    now = utc_now()
    lifetime = MEMBER_LIFETIME if member_id is not None else GUEST_LIFETIME
    record = BrowserSession(
        token_digest=sha256(token.encode("ascii")).hexdigest(),
        csrf_token=token_urlsafe(32),
        expires_at=now + timedelta(seconds=lifetime),
        member_id=member_id,
    )
    digest = previous.token_digest if previous else None
    if not BrowserSessionRepository(session).replace(record, now, digest):
        raise FormExpired
    return record, token, lifetime


def set_session_cookie(request: Request, response: Response, token: str, lifetime: int) -> None:
    response.set_cookie(
        COOKIE, token, max_age=lifetime, httponly=True, samesite="lax",
        secure=request.app.state.secure_cookie or request.url.scheme == "https",
    )


def clear_session_cookie(request: Request, response: Response) -> None:
    set_session_cookie(request, response, "", 0)

"""HTML authentication forms and session transitions."""
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from app.auth.accounts import Accounts, InvalidAccount
from app.auth.passwords import PASSWORD_MAX, PASSWORD_MIN
from app.auth.sessions import (
    CurrentBrowser, DatabaseSession, clear_session_cookie, issue_session, require_member,
    set_session_cookie, verify_form,
)
from app.problems import SignInRequired
from app.repositories.browser_sessions import BrowserSessionRepository
from app.repositories.members import MemberRepository
from app.views import redirect, render

router = APIRouter(default_response_class=HTMLResponse)
FormString = Annotated[str, Form()]
LOGIN_NOTICES = {"registered": "가입이 완료되었습니다. 새 계정으로 로그인해 주세요.", "logout": "로그아웃했습니다."}


def account_form(request: Request, page: str, session: DatabaseSession, active: CurrentBrowser,
                 **context: object) -> Response:
    if active and active.member_id is not None:
        return redirect(request, "memo_list")
    cookies = None
    if active is None:
        request.state.browser_session, token, lifetime = issue_session(session)
        cookies = (token, lifetime)
    response = render(request, "account_form.html", page=page, password_min=PASSWORD_MIN,
                      password_max=PASSWORD_MAX, **context)
    if cookies is not None:
        set_session_cookie(request, response, *cookies)
    return response


@router.get("/login")
def login_form(request: Request, session: DatabaseSession, active: CurrentBrowser, notice: str = "") -> Response:
    return account_form(request, "login", session, active, notice=LOGIN_NOTICES.get(notice))


@router.post("/login", dependencies=[Depends(verify_form)])
def login(request: Request, session: DatabaseSession, active: CurrentBrowser,
          username: FormString = "", password: FormString = "") -> Response:
    if active and active.member_id is not None:
        return redirect(request, "memo_list")
    member = Accounts(MemberRepository(session)).authenticate(username, password)
    if member is None:
        return account_form(request, "login", session, active, username=username,
                            error="ID 또는 비밀번호를 확인해 주세요.", status_code=401)
    _, token, lifetime = issue_session(session, member_id=member.id, previous=active)
    response = redirect(request, "memo_list", notice="welcome")
    set_session_cookie(request, response, token, lifetime)
    return response


@router.get("/signup")
def signup_form(request: Request, session: DatabaseSession, active: CurrentBrowser) -> Response:
    return account_form(request, "signup", session, active)


@router.post("/signup", dependencies=[Depends(verify_form)])
def signup(request: Request, session: DatabaseSession, active: CurrentBrowser,
           username: FormString = "", display_name: FormString = "", password: FormString = "") -> Response:
    if active and active.member_id is not None:
        return redirect(request, "memo_list")
    try:
        Accounts(MemberRepository(session)).register(username, display_name, password)
    except InvalidAccount as error:
        return account_form(request, "signup", session, active, username=username,
                            display_name=display_name, errors=error.errors, status_code=422)
    return redirect(request, "login_form", notice="registered")


@router.post("/logout", dependencies=[Depends(require_member), Depends(verify_form)])
def logout(request: Request, session: DatabaseSession, active: CurrentBrowser) -> Response:
    if active is None:
        raise SignInRequired
    BrowserSessionRepository(session).revoke(active.token_digest)
    response = redirect(request, "login_form", notice="logout")
    clear_session_cookie(request, response)
    return response

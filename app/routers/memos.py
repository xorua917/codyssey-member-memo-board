"""SSR pages and protected form endpoints for memos."""
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.auth.sessions import (
    CurrentBrowser, DatabaseSession, SignedInMember, require_member, verify_form,
)
from app.repositories.boards import BoardRepository
from app.repositories.memos import MemoRepository
from app.services.memos import BODY_LIMIT, CATEGORIES, TITLE_LIMIT, InvalidMemo, MemoDraft, MemoService
from app.views import redirect, render

public_router = APIRouter(default_response_class=HTMLResponse)
# Reject unauthenticated requests to every memo route before it reads or changes a memo.
router = APIRouter(default_response_class=HTMLResponse, dependencies=[Depends(require_member)])
DETAIL_NOTICES = {
    "created": "메모를 저장했습니다.",
    "updated": "메모를 수정했습니다.",
    "shared": "다른 회원이 이 메모를 읽을 수 있습니다.",
    "withdrawn": "공유를 중지했습니다. 이제 작성자만 읽을 수 있습니다.",
}


def get_service(session: DatabaseSession) -> MemoService:
    return MemoService(MemoRepository(session), BoardRepository(session))


def read_draft(
    title: Annotated[str, Form()] = "",
    body: Annotated[str, Form()] = "",
    category: Annotated[str, Form()] = CATEGORIES[0],
    board: Annotated[str, Form()] = "",
) -> MemoDraft:
    return MemoDraft(title, body, category, board)


Service = Annotated[MemoService, Depends(get_service)]
Draft = Annotated[MemoDraft, Depends(read_draft)]


def render_form(
    request: Request, service: MemoService, draft: MemoDraft, *,
    memo_id: int | None = None, errors: dict[str, str] | None = None,
) -> Response:
    return render(
        request, "memo_form.html", page="edit" if memo_id else "new",
        draft=draft, memo_id=memo_id, errors=errors or {}, categories=CATEGORIES,
        boards=service.boards.all(), title_limit=TITLE_LIMIT, body_limit=BODY_LIMIT,
        status_code=422 if errors else 200,
    )


@public_router.get("/")
def home(request: Request, service: Service, active: CurrentBrowser) -> Response:
    recent = service.list(active.member, limit=3) if active and active.member else []
    return render(request, "home.html", page="home", memos=recent)


@router.get("/memos")
def memo_list(request: Request, service: Service, member: SignedInMember,
              q: str = "", board: str = "", scope: str = "", notice: str = "") -> Response:
    query = q.strip()[:80]
    boards = service.boards.all()
    selected = board if any(item.slug == board for item in boards) else ""
    mine = scope == "mine"
    return render(
        request, "memo_list.html", page="list",
        memos=service.list(member, query=query, board=selected, mine=mine),
        query=query, boards=boards, selected=selected, mine=mine,
        notice={"welcome": f"{member.display_name}님 환영합니다.", "deleted": "메모를 삭제했습니다."}.get(notice),
    )


@router.get("/memos/new")
def memo_new(request: Request, service: Service) -> Response:
    return render_form(request, service, MemoDraft())


@router.post("/memos", response_class=RedirectResponse, status_code=303, dependencies=[Depends(verify_form)])
def memo_create(request: Request, service: Service, draft: Draft, member: SignedInMember) -> Response:
    try:
        memo = service.create(draft, member)
    except InvalidMemo as error:
        return render_form(request, service, draft, errors=error.errors)
    return redirect(request, "memo_detail", memo_id=memo.id, notice="created")


@router.get("/memos/{memo_id}")
def memo_detail(request: Request, memo_id: int, service: Service, member: SignedInMember, notice: str = "") -> Response:
    memo = service.get(memo_id, member)
    if (notice == "shared" and memo.state != "shared") or (notice == "withdrawn" and memo.state != "draft"):
        notice = ""
    return render(
        request, "memo_detail.html", page="detail", memo=memo,
        notice=DETAIL_NOTICES.get(notice) if memo.author_id == member.id else None,
    )


@router.get("/memos/{memo_id}/edit")
def memo_edit(request: Request, memo_id: int, service: Service, member: SignedInMember) -> Response:
    memo = service.get(memo_id, member, owner=True)
    return render_form(request, service, memo.as_draft(), memo_id=memo_id)


@router.post("/memos/{memo_id}/edit", response_class=RedirectResponse, status_code=303,
             dependencies=[Depends(verify_form)])
def memo_update(request: Request, memo_id: int, service: Service, draft: Draft, member: SignedInMember) -> Response:
    try:
        service.update(memo_id, draft, member)
    except InvalidMemo as error:
        return render_form(request, service, draft, memo_id=memo_id, errors=error.errors)
    return redirect(request, "memo_detail", memo_id=memo_id, notice="updated")


@router.get("/memos/{memo_id}/delete")
def memo_delete_form(request: Request, memo_id: int, service: Service, member: SignedInMember) -> Response:
    return render(request, "memo_delete.html", page="detail", memo=service.get(memo_id, member, owner=True))


@router.post("/memos/{memo_id}/delete", response_class=RedirectResponse, status_code=303,
             dependencies=[Depends(verify_form)])
def memo_delete(request: Request, memo_id: int, service: Service, member: SignedInMember) -> RedirectResponse:
    service.delete(memo_id, member)
    return redirect(request, "memo_list", notice="deleted")


@router.post("/memos/{memo_id}/share", response_class=RedirectResponse, status_code=303,
             dependencies=[Depends(verify_form)])
def memo_share(request: Request, memo_id: int, service: Service, member: SignedInMember) -> RedirectResponse:
    service.change_sharing(memo_id, member, share=True)
    return redirect(request, "memo_detail", memo_id=memo_id, notice="shared")


@router.post("/memos/{memo_id}/withdraw", response_class=RedirectResponse, status_code=303,
             dependencies=[Depends(verify_form)])
def memo_withdraw(request: Request, memo_id: int, service: Service, member: SignedInMember) -> RedirectResponse:
    service.change_sharing(memo_id, member, share=False)
    return redirect(request, "memo_detail", memo_id=memo_id, notice="withdrawn")

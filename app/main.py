"""Uvicorn entry point, lifespan, and consistent HTML error handling."""
from contextlib import asynccontextmanager
from os import environ
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app.database import Database, default_database_path
from app.problems import PageProblem, SignInRequired
from app.repositories.boards import BoardRepository
from app.routers.accounts import router as accounts
from app.routers.memos import public_router, router as memos
from app.services.memos import MemoNotFound
from app.views import PROJECT, redirect, render

MEMO_GUIDANCE = {
    "memo_edit": "수정할 메모를 찾을 수 없습니다. 목록에서 다시 선택해 주세요.",
    "memo_update": "수정할 메모를 찾을 수 없습니다. 목록에서 다시 선택해 주세요.",
    "memo_delete_form": "삭제할 메모를 찾을 수 없습니다. 목록에서 현재 기록을 확인해 주세요.",
    "memo_delete": "삭제할 메모를 찾을 수 없습니다. 목록에서 현재 기록을 확인해 주세요.",
}


def create_app(database_path: Path | None = None, *, secure_cookie: bool | None = None) -> FastAPI:
    database = Database((database_path or default_database_path()).resolve())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            database.initialize()
            with database.sessions() as session:
                BoardRepository(session).ensure_defaults()
            yield
        finally:
            database.engine.dispose()

    app = FastAPI(title="메모 공유함", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.database = database
    app.state.secure_cookie = environ.get("MEMBER_MEMO_SECURE_COOKIE") == "1" if secure_cookie is None else secure_cookie
    app.mount("/static", StaticFiles(directory=PROJECT / "static"), name="static")
    app.include_router(accounts)
    app.include_router(public_router)
    app.include_router(memos)

    @app.exception_handler(SignInRequired)
    async def sign_in(request: Request, error: SignInRequired) -> Response:
        return redirect(request, "login_form")

    @app.exception_handler(PageProblem)
    async def page_problem(request: Request, error: PageProblem) -> Response:
        message = error.message
        if isinstance(error, MemoNotFound):
            route_name = getattr(request.scope.get("route"), "name", None)
            message = MEMO_GUIDANCE.get(route_name, message)
        return render(request, "problem.html", title=error.title, guidance=message, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> Response:
        return render(request, "problem.html", title="요청을 확인해 주세요",
                      guidance="주소와 입력값을 확인한 뒤 다시 시도해 주세요.", status_code=422)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> Response:
        title = "페이지를 찾을 수 없습니다" if error.status_code == 404 else "요청을 처리할 수 없습니다"
        response = render(request, "problem.html", title=title, guidance="홈에서 이동할 화면을 선택해 주세요.",
                          status_code=error.status_code)
        response.headers.update(error.headers or {})
        return response

    return app


app = create_app()

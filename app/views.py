"""Common Jinja rendering and template paths."""
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates

PROJECT = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=PROJECT / "templates")


def render(request: Request, template: str, *, status_code: int = 200, **context: object) -> Response:
    active = getattr(request.state, "browser_session", None)
    return templates.TemplateResponse(
        request=request, name=template,
        context={
            "viewer": active.member if active else None,
            "form_token": active.csrf_token if active else "",
            **context,
        },
        status_code=status_code, headers={"Cache-Control": "no-store"},
    )


def redirect(request: Request, name: str, *, notice: str = "", **params: object) -> RedirectResponse:
    path = request.url_for(name, **params).path
    if notice:
        path += "?" + urlencode({"notice": notice})
    return RedirectResponse(path, status_code=303, headers={"Cache-Control": "no-store"})

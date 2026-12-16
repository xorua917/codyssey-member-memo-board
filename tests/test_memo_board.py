"""Test actual HTTP form submissions, Jinja pages, and SQLite persistence."""
import re
import socket
import sqlite3
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from http.cookiejar import CookieJar
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, Request, build_opener
import unittest

from uvicorn import Config, Server

from app.auth.passwords import hash_password
from app.main import create_app
from app.seed_demo import DEMO_ACCOUNTS


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class Page:
    status: int
    body: str
    location: str
    content_type: str
    headers: dict[str, str]


@contextmanager
def serve(database: Path, *, secure_cookie: bool = False):
    app = create_app(database, secure_cookie=secure_cookie)
    server = Server(Config(app, log_level="critical", ws="none", timeout_graceful_shutdown=2))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        worker = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            deadline = monotonic() + 8
            while not server.started and worker.is_alive() and monotonic() < deadline:
                sleep(0.02)
            if not server.started:
                raise RuntimeError("The test server did not start.")
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            worker.join(timeout=6)
            if worker.is_alive():
                raise RuntimeError("The test server did not stop.")


class Client:
    """A browser-like cookie jar with explicit access to redirect responses."""

    def __init__(self, base: str) -> None:
        self.base = base
        self.cookies = CookieJar()
        self.opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPCookieProcessor(self.cookies))
        self.csrf_token = ""

    def request(self, path: str, form: dict[str, str] | None = None, *,
                headers: dict[str, str] | None = None, include_token: bool = True) -> Page:
        data = None
        if form is not None:
            fields = {"csrf_token": self.csrf_token, **form} if include_token else form
            data = urlencode(fields).encode("utf-8")
        try:
            response = self.opener.open(Request(self.base + path, data=data, headers=headers or {}), timeout=6)
        except HTTPError as error:
            response = error
        with response:
            body = response.read().decode("utf-8")
            token = re.search(r'name="csrf_token" value="([^"]+)"', body)
            if token:
                self.csrf_token = token[1]
            return Page(response.code, body, response.headers.get("Location", ""),
                        response.headers.get_content_type(), {k.lower(): v for k, v in response.headers.items()})

    def login(self, username: str = "demo_mina", password: str = "mina-demo-2026") -> Page:
        self.request("/login")
        response = self.request("/login", {"username": username, "password": password})
        if response.status == 303:
            self.request(response.location)
        return response


def seed_accounts(database: Path) -> None:
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.executemany(
            "INSERT INTO members (username, display_name, password_hash) VALUES (?, ?, ?)",
            [(username, name, hash_password(password)) for username, name, password in DEMO_ACCOUNTS],
        )


class MemoBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        resources = ExitStack()
        cls.addClassCleanup(resources.close)
        cls.directory = Path(resources.enter_context(TemporaryDirectory()))
        cls.database = cls.directory / "tests.sqlite3"
        cls.base = resources.enter_context(serve(cls.database))
        seed_accounts(cls.database)

    def setUp(self):
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("DELETE FROM memos")
        self.client = Client(self.base)
        self.assertEqual(self.client.login().status, 303)

    def get(self, path: str) -> Page:
        return self.client.request(path)

    def post(self, path: str, title: str, body: str, category: str = "학습") -> Page:
        return self.client.request(path, {"title": title, "body": body, "category": category, "board": "study"})

    def add(self, title: str, body: str = "학습 기록", category: str = "학습") -> str:
        result = self.post("/memos", title, body, category)
        self.assertEqual(result.status, 303)
        self.assertRegex(result.location, r"^/memos/[0-9]+\?notice=created$")
        return urlsplit(result.location).path

    def rows(self):
        with closing(sqlite3.connect(self.database)) as connection:
            return connection.execute(
                "SELECT id, title, body, category, created_at, updated_at FROM memos ORDER BY id"
            ).fetchall()

    def test_home_and_empty_list_are_html(self):
        home = self.get("/")
        self.assertEqual((home.status, home.content_type), (200, "text/html"))
        self.assertIn('lang="ko"', home.body)
        self.assertIn("공유한 메모는 로그인한 회원끼리 읽을 수 있어요.", home.body)
        self.assertIn(f'href="{self.base}/memos"', home.body)
        self.assertIn(f'href="{self.base}/memos/new"', home.body)
        listing = self.get("/memos")
        self.assertEqual((listing.status, listing.content_type), (200, "text/html"))
        self.assertIn("저장한 메모가 아직 없어요", listing.body)

    def test_create_then_refresh_does_not_duplicate(self):
        form = self.get("/memos/new")
        self.assertEqual(form.status, 200)
        self.assertIn('method="post"', form.body)
        self.assertIn(f'action="{self.base}/memos"', form.body)
        self.assertIn(f'href="{self.base}/memos">취소', form.body)
        result = self.post("/memos", "  첫 메모  ", "  첫 줄\n다음 줄  ", "아이디어")
        self.assertEqual(result.status, 303)
        for _ in range(2):
            detail = self.get(result.location)
            self.assertEqual((detail.status, detail.content_type), (200, "text/html"))
            for text in ("첫 메모", "첫 줄\n다음 줄", "아이디어", "메모 번호", "작성일 (UTC)", "수정일 (UTC)"):
                self.assertIn(text, detail.body)
            self.assertEqual(len(re.findall(r'<time datetime="[^"]+Z">', detail.body)), 2)
        (row,) = self.rows()
        self.assertEqual(row[1:4], ("첫 메모", "첫 줄\n다음 줄", "아이디어"))
        self.assertEqual(row[4], row[5])
        self.assertIn("첫 메모", self.get("/memos").body)

    def test_edit_then_refresh_keeps_one_row(self):
        detail = self.add("원래 제목", "원래 내용")
        old = self.rows()[0]
        form = self.get(detail + "/edit")
        self.assertEqual((form.status, form.content_type), (200, "text/html"))
        self.assertIn('value="원래 제목"', form.body)
        self.assertIn("원래 내용</textarea>", form.body)
        result = self.post(detail + "/edit", "새 제목", "새 내용", "일상")
        self.assertEqual((result.status, result.location), (303, detail + "?notice=updated"))
        for _ in range(2):
            self.assertIn("메모를 수정했습니다.", self.get(result.location).body)
        (row,) = self.rows()
        self.assertEqual(row[:5], (old[0], "새 제목", "새 내용", "일상", old[4]))
        self.assertGreater(row[5], old[5])

    def test_delete_confirmation_and_cancel_preserve_data_until_post(self):
        detail = self.add("삭제 확인 대상")
        page = self.get(detail)
        self.assertIn(f'href="{self.base}{detail}/edit">수정', page.body)
        self.assertIn(f'href="{self.base}{detail}/delete">삭제', page.body)
        self.assertIn(f'href="{self.base}/memos"', page.body)
        confirm = self.get(detail + "/delete")
        self.assertEqual((confirm.status, confirm.content_type), (200, "text/html"))
        self.assertIn("삭제 확인 대상", confirm.body)
        self.assertIn(f'href="{self.base}{detail}">취소', confirm.body)
        self.assertIn(f'method="post" action="{self.base}{detail}/delete"', confirm.body)
        self.assertEqual(self.get(detail).status, 200)
        self.assertEqual(len(self.rows()), 1)
        deleted = self.client.request(detail + "/delete", {})
        self.assertEqual((deleted.status, deleted.location), (303, "/memos?notice=deleted"))
        for _ in range(2):
            self.assertIn("메모를 삭제했습니다.", self.get(deleted.location).body)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.get(detail).status, 404)

    def test_search_filters_only_title_and_escapes_wildcards(self):
        self.add("FastAPI 100% 정리")
        self.add("FastAPI 시작하기")
        self.add("오늘의 운동", "본문에만 FastAPI 포함")
        self.add("밑줄_예제")
        search = self.get("/memos?" + urlencode({"q": " FastAPI "}))
        self.assertEqual((search.status, search.content_type), (200, "text/html"))
        self.assertIn('value="FastAPI"', search.body)
        self.assertIn("2개", search.body)
        self.assertIn("FastAPI 100% 정리", search.body)
        self.assertIn("FastAPI 시작하기", search.body)
        self.assertNotIn("오늘의 운동", search.body)
        percent = self.get("/memos?q=%25")
        self.assertIn("FastAPI 100% 정리", percent.body)
        self.assertNotIn("FastAPI 시작하기", percent.body)
        underscore = self.get("/memos?q=_")
        self.assertIn("밑줄_예제", underscore.body)
        self.assertIn("1개", underscore.body)
        empty = self.get("/memos?q=abcdef")
        self.assertIn("제목에 포함된 메모가 없습니다.", empty.body)

    def test_required_fields_report_errors_and_preserve_form_values(self):
        result = self.post("/memos", "   ", "남겨 둘 내용", "아이디어")
        self.assertEqual((result.status, result.content_type), (422, "text/html"))
        self.assertIn("제목을 입력해 주세요.", result.body)
        self.assertIn('aria-invalid="true"', result.body)
        self.assertIn("남겨 둘 내용</textarea>", result.body)
        self.assertIn('value="아이디어" selected', result.body)
        self.assertEqual(self.rows(), [])
        missing_fields = self.client.request("/memos", {})
        self.assertEqual(missing_fields.status, 422)
        self.assertIn("제목을 입력해 주세요.", missing_fields.body)
        self.assertIn("내용을 입력해 주세요.", missing_fields.body)
        detail = self.add("변경 전", "저장된 값")
        result = self.post(detail + "/edit", "수정 중", "\n\t")
        self.assertEqual(result.status, 422)
        self.assertIn("내용을 입력해 주세요.", result.body)
        self.assertIn('value="수정 중"', result.body)
        self.assertEqual(self.rows()[0][1:3], ("변경 전", "저장된 값"))

    def test_large_and_invalid_inputs_do_not_write(self):
        result = self.post("/memos", "가" * 81, "나" * 4001, "지원하지 않는 분류")
        self.assertEqual(result.status, 422)
        for message in ("80자까지", "4,000자까지", "목록에서 분류를 선택"):
            self.assertIn(message, result.body)
        self.assertEqual(self.rows(), [])
        limit = self.post("/memos", "가" * 80, "나" * 4000)
        self.assertEqual(limit.status, 303)

    def test_recent_memos_use_last_update_and_limit(self):
        paths = [self.add(title) for title in ("첫 메모", "둘째 메모", "셋째 메모", "넷째 메모")]
        home = self.get("/").body
        self.assertNotIn("첫 메모", home)
        self.assertLess(home.index("넷째 메모"), home.index("셋째 메모"))
        self.assertEqual(self.post(paths[0] + "/edit", "다시 고친 메모", "본문").status, 303)
        listing = self.get("/memos").body
        self.assertLess(listing.index("다시 고친 메모"), listing.index("넷째 메모"))
        self.assertNotIn("둘째 메모", self.get("/").body)

    def test_missing_memo_returns_a_404_page(self):
        detail = "/memos/999999999"
        guidance = {
            detail: "주소를 확인하거나",
            detail + "/edit": "수정할 메모를 찾을 수 없습니다.",
            detail + "/delete": "삭제할 메모를 찾을 수 없습니다.",
            "/memos/999999999999999999999": "주소를 확인하거나",
        }
        for path, message in guidance.items():
            with self.subTest(path=path):
                page = self.get(path)
                self.assertEqual((page.status, page.content_type), (404, "text/html"))
                self.assertIn("해당 메모를 찾을 수 없습니다.", page.body)
                self.assertIn(message, page.body)
                self.assertIn(f'href="{self.base}/memos">메모 목록으로', page.body)
        edit = self.post(detail + "/edit", "제목", "내용")
        remove = self.client.request(detail + "/delete", {})
        for action, page in (("edit", edit), ("delete", remove)):
            self.assertEqual((page.status, page.content_type), (404, "text/html"))
            self.assertIn(guidance[f"{detail}/{action}"], page.body)

    def test_html_markup_in_content_is_displayed_as_text(self):
        path = self.add("<b>제목</b>", "<em>본문</em>")
        detail = self.get(path)
        self.assertIn("&lt;b&gt;제목&lt;/b&gt;", detail.body)
        self.assertIn("&lt;em&gt;본문&lt;/em&gt;", detail.body)
        self.assertNotIn("<em>본문</em>", detail.body)

    def test_data_survives_restart_with_a_new_session_factory(self):
        path = self.directory / "restart.sqlite3"
        with serve(path) as first:
            seed_accounts(path)
            client = Client(first)
            self.assertEqual(client.login().status, 303)
            created = client.request("/memos", {"title": "재시작 확인", "body": "파일 저장", "board": "study"})
            self.assertEqual(created.status, 303)
        with closing(sqlite3.connect(path)) as connection:
            self.assertEqual(connection.execute("SELECT title FROM memos").fetchall(), [("재시작 확인",)])
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            self.assertCountEqual(tables, [("members",), ("boards",), ("memos",), ("browser_sessions",)])
        with serve(path) as second:
            client.base = second
            opened = client.request(urlsplit(created.location).path)
            self.assertEqual(opened.status, 200)
            self.assertIn("파일 저장", opened.body)


if __name__ == "__main__":
    unittest.main()

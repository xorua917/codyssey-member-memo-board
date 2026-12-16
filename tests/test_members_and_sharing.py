"""Exercise authentication and memo sharing through two independent HTTP clients."""
import sqlite3
import unittest
from contextlib import ExitStack, closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth.sessions import COOKIE
from app.database import Database
from app.models import Board, Member, Memo
from test_memo_board import Client, seed_accounts, serve


class MembersAndSharingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        resources = ExitStack()
        cls.addClassCleanup(resources.close)
        cls.path = Path(resources.enter_context(TemporaryDirectory())) / "members.sqlite3"
        cls.base = resources.enter_context(serve(cls.path))
        seed_accounts(cls.path)

    def setUp(self):
        self.execute("DELETE FROM memos")
        self.execute("DELETE FROM browser_sessions")
        self.execute("DELETE FROM members WHERE username NOT IN ('demo_mina', 'demo_jun')")
        self.guest = Client(self.base)

    def execute(self, sql, parameters=()):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            return connection.execute(sql, parameters).fetchall()

    def signed_in(self, other: bool = False) -> Client:
        client = Client(self.base)
        username, password = ("demo_jun", "jun-demo-2026") if other else ("demo_mina", "mina-demo-2026")
        self.assertEqual(client.login(username, password).status, 303)
        return client

    def create_memo(self, client: Client, title: str = "상태를 바꾸는 기록", board: str = "study") -> str:
        result = client.request("/memos", {"title": title, "body": "학습 내용을 정리한 메모입니다.", "board": board})
        self.assertEqual(result.status, 303, result.body)
        return urlsplit(result.location).path

    def test_public_home_and_login_and_protected_get_post(self):
        home = self.guest.request("/")
        self.assertEqual((home.status, home.content_type), (200, "text/html"))
        self.assertIn("로그인", home.body)
        self.assertIn("회원가입", home.body)
        self.assertNotIn("메모 목록", home.body)
        login = self.guest.request("/login")
        self.assertEqual(login.status, 200)
        self.assertIn("메모를 읽거나 작성하려면 로그인해 주세요.", login.body)
        self.assertEqual(self.guest.request("/signup").status, 200)
        for path in ("/memos", "/memos/new", "/memos/1", "/memos/1/edit", "/memos/1/delete"):
            with self.subTest(path=path, method="GET"):
                response = self.guest.request(path)
                self.assertEqual((response.status, response.location), (303, "/login"))
        for path in ("/memos", "/memos/1/edit", "/memos/1/delete", "/memos/1/share", "/memos/1/withdraw", "/logout"):
            with self.subTest(path=path, method="POST"):
                response = self.guest.request(path, {})
                self.assertEqual((response.status, response.location), (303, "/login"))

    def test_login_failure_feedback_and_successful_session_rotation(self):
        form = self.guest.request("/login")
        cookie_before = next(iter(self.guest.cookies)).value
        csrf_before = self.guest.csrf_token
        self.assertIn("HttpOnly", form.headers["set-cookie"])
        self.assertIn("SameSite=lax", form.headers["set-cookie"])
        self.assertEqual(form.headers["cache-control"], "no-store")
        bad = self.guest.request("/login", {"username": "demo_mina", "password": "wrong-password"})
        self.assertEqual(bad.status, 401)
        self.assertIn("ID 또는 비밀번호를 확인해 주세요.", bad.body)
        self.assertNotIn("wrong-password", bad.body)
        self.assertEqual(next(iter(self.guest.cookies)).value, cookie_before)
        login = self.guest.request("/login", {"username": "DEMO_MINA", "password": "mina-demo-2026"})
        self.assertEqual((login.status, login.location), (303, "/memos?notice=welcome"))
        cookie_after = next(iter(self.guest.cookies)).value
        self.assertNotEqual(cookie_before, cookie_after)
        page = self.guest.request(login.location)
        self.assertIn("미나님 환영합니다.", page.body)
        self.assertIn("로그아웃", page.body)
        self.assertNotEqual(self.guest.csrf_token, csrf_before)
        [(digest,)] = self.execute("SELECT token_digest FROM browser_sessions")
        self.assertEqual(digest, sha256(cookie_after.encode("ascii")).hexdigest())
        old = Client(self.base).request("/memos", headers={"Cookie": f"{COOKIE}={cookie_before}"})
        self.assertEqual((old.status, old.location), (303, "/login"))

    def test_https_mode_sets_secure_cookie(self):
        with TemporaryDirectory() as directory, serve(Path(directory) / "secure.sqlite3", secure_cookie=True) as url:
            response = Client(url).request("/login")
            self.assertIn("; Secure", response.headers["set-cookie"])

    def test_logout_revokes_server_session_and_browser_cookie(self):
        member = self.signed_in()
        old_cookie = next(iter(member.cookies)).value
        self.assertEqual(member.request("/logout").status, 405)
        response = member.request("/logout", {})
        self.assertEqual((response.status, response.location), (303, "/login?notice=logout"))
        self.assertIn("Max-Age=0", response.headers["set-cookie"])
        self.assertEqual(self.execute("SELECT COUNT(*) FROM browser_sessions"), [(0,)])
        self.assertIn("로그아웃했습니다.", member.request(response.location).body)
        self.assertNotIn("로그아웃", member.request("/").body)
        stale = Client(self.base).request("/memos", headers={"Cookie": f"{COOKIE}={old_cookie}"})
        self.assertEqual(stale.status, 303)

    def test_expired_session_is_rejected(self):
        member = self.signed_in()
        self.execute("UPDATE browser_sessions SET expires_at = '2000-01-01 00:00:00'")
        response = member.request("/memos", {"title": "저장되면 안 되는 글", "body": "본문", "board": "study"})
        self.assertEqual((response.status, response.location), (303, "/login"))
        self.assertEqual(self.execute("SELECT COUNT(*) FROM memos"), [(0,)])

    def test_form_tokens_are_checked_for_guest_and_member_writes(self):
        self.guest.request("/login")
        self.assertEqual(self.guest.request("/login", {}, include_token=False).status, 403)
        self.assertEqual(self.guest.request("/signup", {"csrf_token": "틀린 토큰"}).status, 403)
        member = self.signed_in()
        other = self.signed_in(other=True)
        response = member.request("/memos", {"csrf_token": other.csrf_token, "title": "제목", "body": "본문", "board": "study"})
        self.assertEqual((response.status, response.content_type), (403, "text/html"))
        self.assertIn("양식을 다시 열어 주세요", response.body)
        self.assertEqual(member.request("/logout", {}, include_token=False).status, 403)
        self.assertEqual(member.request("/memos").status, 200)
        self.assertEqual(self.execute("SELECT COUNT(*) FROM memos"), [(0,)])

    def test_signup_hashes_passwords_and_handles_duplicate_and_invalid_values(self):
        password = "fictional-long-password"
        fields = {"username": "new_member", "display_name": "새 회원", "password": password}
        self.guest.request("/signup")
        invalid = self.guest.request("/signup", {**fields, "password": "short"})
        self.assertEqual(invalid.status, 422)
        self.assertIn("10~128자", invalid.body)
        self.assertEqual(self.execute("SELECT COUNT(*) FROM members"), [(2,)])
        registered = self.guest.request("/signup", fields)
        self.assertEqual((registered.status, registered.location), (303, "/login?notice=registered"))
        self.assertIn("가입이 완료되었습니다.", self.guest.request(registered.location).body)
        duplicate = self.guest.request("/signup", {**fields, "username": "NEW_MEMBER"})
        self.assertEqual(duplicate.status, 422)
        self.assertIn("이미 사용 중인 ID입니다.", duplicate.body)
        saved = self.guest.request("/signup", {**fields, "username": "second_member"})
        self.assertEqual(saved.status, 303)
        hashes = self.execute("SELECT password_hash FROM members WHERE username LIKE '%member' ORDER BY username")
        self.assertEqual(len(hashes), 2)
        self.assertNotEqual(hashes[0], hashes[1])
        for (encoded,) in hashes:
            self.assertTrue(encoded.startswith("pbkdf2_sha256$600000$"))
            self.assertNotIn(password, encoded)
        self.assertEqual(self.guest.login("new_member", password).status, 303)

    def test_two_members_observe_publish_and_withdraw_transitions(self):
        author, reader = self.signed_in(), self.signed_in(other=True)
        path = self.create_memo(author)
        draft = author.request(path)
        self.assertIn('data-state="draft"', draft.body)
        self.assertIn("나만 보기", draft.body)
        self.assertNotIn("상태를 바꾸는 기록", reader.request("/memos").body)
        self.assertEqual(reader.request(path).status, 404)
        shared = author.request(path + "/share", {})
        self.assertEqual((shared.status, shared.location), (303, path + "?notice=shared"))
        self.assertIn("다른 회원이 이 메모를 읽을 수 있습니다.", author.request(shared.location).body)
        listing = reader.request("/memos")
        self.assertIn("상태를 바꾸는 기록", listing.body)
        reading = reader.request(path)
        self.assertIn('data-state="shared"', reading.body)
        for term in ("학습 노트", "작성자", "미나"):
            self.assertIn(term, reading.body)
        self.assertNotIn("공유 중지", reading.body)
        self.assertEqual(author.request(path + "/share", {}).status, 409)
        withdrawn = author.request(path + "/withdraw", {})
        self.assertEqual((withdrawn.status, withdrawn.location), (303, path + "?notice=withdrawn"))
        after = author.request(withdrawn.location)
        self.assertIn("공유를 중지했습니다.", after.body)
        self.assertIn('data-state="draft"', after.body)
        self.assertEqual(reader.request(path).status, 404)
        self.assertNotIn("상태를 바꾸는 기록", reader.request("/memos").body)
        self.assertEqual(self.execute("SELECT state FROM memos"), [("draft",)])

    def test_other_member_can_read_shared_memo_and_cannot_change_it(self):
        author, reader = self.signed_in(), self.signed_in(other=True)
        path = self.create_memo(author)
        author.request(path + "/share", {})
        self.assertEqual(reader.request(path).status, 200)
        for action in ("edit", "delete"):
            self.assertEqual(reader.request(path + "/" + action).status, 403)
        for action in ("edit", "delete", "share", "withdraw"):
            result = reader.request(path + "/" + action, {"title": "외부 수정", "body": "본문", "board": "ideas"})
            self.assertEqual((result.status, result.content_type), (403, "text/html"))
            self.assertIn("작성자만 변경할 수 있습니다", result.body)
        self.assertEqual(self.execute("SELECT title, state FROM memos"), [("상태를 바꾸는 기록", "shared")])

    def test_search_board_and_scope_filter_only_visible_memos(self):
        author, reader = self.signed_in(), self.signed_in(other=True)
        public = self.create_memo(author, "자료 정리", "study")
        self.create_memo(author, "자료 비공개", "study")
        self.create_memo(reader, "자료 아이디어", "ideas")
        author.request(public + "/share", {})
        results = reader.request("/memos?" + urlencode({"q": "자료", "board": "study"})).body
        self.assertIn("자료 정리", results)
        self.assertNotIn("자료 비공개", results)
        self.assertNotIn("자료 아이디어", results)
        mine = reader.request("/memos?scope=mine").body
        self.assertIn("자료 아이디어", mine)
        self.assertNotIn("자료 정리", mine)

    def test_orm_relationships_and_restrict_parent_deletion(self):
        member = self.signed_in()
        path = self.create_memo(member)
        database = Database(self.path)
        self.addCleanup(database.engine.dispose)
        with database.sessions() as session:
            memo = session.get(Memo, int(path.rsplit("/", 1)[1]))
            board = session.scalar(select(Board).where(Board.slug == "study"))
            author = session.scalar(select(Member).where(Member.username == "demo_mina"))
            self.assertIs(memo.board, board)
            self.assertIs(memo.author, author)
            self.assertIn(memo, board.memos)
            self.assertIn(memo, author.memos)
            for parent in (board, author):
                session.delete(parent)
                with self.assertRaises(IntegrityError):
                    session.commit()
                session.rollback()
            self.assertEqual(session.get(Memo, memo.id).title, "상태를 바꾸는 기록")


if __name__ == "__main__":
    unittest.main()

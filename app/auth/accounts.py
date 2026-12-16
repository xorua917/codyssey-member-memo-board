"""Normalize account input and share credential rules between the login and signup forms."""
import re

from app.auth.passwords import DUMMY_HASH, PASSWORD_MAX, PASSWORD_MIN, hash_password, verify_password
from app.models.member import Member
from app.repositories.members import MemberRepository

USERNAME = re.compile(r"[a-z0-9_]{3,32}")


class InvalidAccount(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("Invalid account details")
        self.errors = errors


class Accounts:
    def __init__(self, members: MemberRepository) -> None:
        self.members = members

    def authenticate(self, username: str, password: str) -> Member | None:
        username = username.strip().lower()
        if len(password) > PASSWORD_MAX:
            return None
        member = self.members.by_username(username) if USERNAME.fullmatch(username) else None
        matches = verify_password(password, member.password_hash if member else DUMMY_HASH)
        return member if matches else None

    def register(self, username: str, display_name: str, password: str) -> None:
        username = username.strip().lower()
        display_name = display_name.strip()
        errors = {}
        if not USERNAME.fullmatch(username):
            errors["username"] = "영문 소문자, 숫자, 밑줄을 사용해 3~32자로 입력해 주세요."
        if not 1 <= len(display_name) <= 32 or not display_name.isprintable():
            errors["display_name"] = "표시 이름을 1~32자로 입력해 주세요."
        if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
            errors["password"] = f"비밀번호는 {PASSWORD_MIN}~{PASSWORD_MAX}자로 입력해 주세요."
        if errors:
            raise InvalidAccount(errors)
        if not self.members.create(username, display_name, hash_password(password)):
            raise InvalidAccount({"username": "이미 사용 중인 ID입니다. 다른 ID를 입력해 주세요."})

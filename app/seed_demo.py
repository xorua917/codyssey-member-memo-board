"""Create two clearly labelled local demonstration accounts on request."""
from app.auth.passwords import hash_password
from app.database import Database, default_database_path
from app.repositories.boards import BoardRepository
from app.repositories.members import MemberRepository

DEMO_ACCOUNTS = (
    ("demo_mina", "미나", "mina-demo-2026"),
    ("demo_jun", "준", "jun-demo-2026"),
)


def main() -> None:
    database = Database(default_database_path().resolve())
    try:
        database.initialize()
        with database.sessions() as session:
            BoardRepository(session).ensure_defaults()
            members = MemberRepository(session)
            for username, name, password in DEMO_ACCOUNTS:
                if members.by_username(username) is not None:
                    print(f"{username} · 기존 계정 유지")
                    continue
                created = members.create(username, name, hash_password(password))
                print(f"{username} · {'테스트 계정 등록' if created else '기존 계정 유지'}")
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()

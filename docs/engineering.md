# 설계와 실행 확인

## 실행 환경

Python 3.10 이상을 사용합니다. `requirements.txt`의 범위 내에서 pip가 실행 환경에 맞는 버전을 선택합니다. Windows의 별도 환경에서 같은 테스트 22개를 실행했습니다.

| 패키지 | Python 3.10.11 | Python 3.12.14 |
| --- | --- | --- |
| FastAPI | 0.162.5 | 0.168.1 |
| Uvicorn | 0.54.0 | 0.57.0 |
| SQLAlchemy | 2.0.59 | 2.0.59 |
| Jinja2 | 3.1.6 | 3.1.6 |
| python-multipart | 0.0.32 | 0.0.34 |

| 설정 | 기본값과 역할 |
| --- | --- |
| `MEMBER_MEMO_DB` | 기본 `member_memo.db`. 지정한 경로로 저장 위치를 바꿀 수 있습니다. |
| `MEMBER_MEMO_SECURE_COOKIE` | HTTPS 경로에서는 `1`로 설정해 세션 쿠키의 `Secure` 속성을 강제할 수 있습니다. |
| `python -m app.seed_demo` | README의 테스트 계정을 명시적으로 준비할 때 실행합니다. |

이전 메모 보관함의 `database.db`와 새 서비스의 `member_memo.db`는 각각 독립된 스키마를 사용합니다.

## 브라우저에서 데이터베이스까지

| 레이어 | 담당하는 일 |
| --- | --- |
| [라우터](../app/routers/memos.py) | HTTP 메서드와 폼을 처리하고 SSR 화면 또는 303 응답을 반환합니다. |
| [인증](../app/auth/sessions.py) | `Depends(read_browser_session)`이 쿠키의 식별자로 세션을 찾습니다. `Depends(require_member)`가 보호 경로에 회원 신원을 제공합니다. |
| [서비스](../app/services/memos.py) | 제목·본문·게시판을 검증하고 작성자와 공유 상태를 확인합니다. 화면에 필요한 연관관계 값을 `MemoView`에 담습니다. |
| [저장소](../app/repositories/memos.py) | SQLAlchemy 쿼리와 트랜잭션을 담당합니다. |
| [뷰](../app/views.py) | 요청과 문맥으로 Jinja2 `TemplateResponse`를 만들고 폼 토큰과 사용자 정보를 템플릿에 전달합니다. |

공개 홈은 세션을 선택적으로 읽습니다. 게시판 라우터는 공통 `Depends(require_member)`를 적용해 목록부터 공유 중지까지 동일한 로그인 조건을 사용합니다. 로그인 전 보호 주소를 열면 해당 의존성이 `SignInRequired`를 발생시키고 전역 처리기가 로그인 화면으로 보냅니다. 인증이 확인된 다음, 서비스가 메모별 작성자와 읽기 범위를 확인합니다. [FastAPI 템플릿 문서](https://fastapi.tiangolo.com/advanced/templates/)

### 세션을 선택한 이유

브라우저에는 무작위 세션 ID를 `HttpOnly`·`SameSite=Lax` 쿠키로 보냅니다. DB에는 그 ID의 SHA-256 요약, 폼 토큰, 회원 ID, 만료 시각을 저장합니다. 로그인하면 폼을 열 때 발급한 세션을 지우고 회원 세션을 발급합니다. 로그아웃하면 DB의 세션과 브라우저 쿠키가 제거됩니다. 이 구조로 같은 SSR 폼에서 인증 상태를 유지하면서 로그아웃 시 인증을 즉시 폐기할 수 있습니다.

비회원 폼 세션은 30분, 회원 세션은 발급 후 8시간 동안 유효합니다. 회원가입·로그인·로그아웃과 메모 변경 POST는 세션의 CSRF 토큰을 검사합니다. 비밀번호는 개별 16바이트 솔트로 PBKDF2-HMAC-SHA256을 600,000회 적용해 저장합니다. [OWASP 세션 관리](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) · [OWASP 비밀번호 저장](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)

## 모델과 삭제 정책

```mermaid
erDiagram
    MEMBER ||--o{ MEMO : authors
    BOARD ||--o{ MEMO : contains
    MEMBER o|--o{ BROWSER_SESSION : authenticates
```

- `Member.memos` ↔ `Memo.author`와 `Board.memos` ↔ `Memo.board`는 `relationship(back_populates=...)`로 양방향 탐색을 지원합니다.
- 저장소는 `joinedload`로 작성자와 게시판을 함께 읽습니다. 상세에서 미나가 작성한 메모의 **작성자**와 **게시판**을 SQLite의 관계에 따라 표시합니다.
- 회원과 게시판에 메모가 남아 있으면 외래 키의 `RESTRICT`가 삭제를 막습니다. 게시물이 작성자나 게시판을 잃지 않도록 선택했습니다. 회원 삭제가 가능할 때 그 회원의 세션은 `CASCADE`로 정리됩니다. 모든 SQLite 연결에서 외래 키 검사를 활성화합니다. [SQLAlchemy SQLite 외래 키 문서](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#foreign-key-support)

## 공유 상태와 저장

| 이전 상태 | 요청 | 다음 상태 | 다른 회원의 열람 |
| --- | --- | --- | --- |
| 새 메모 | `POST /memos` | 나만 보기 `draft` | 404 |
| `draft` | `POST /memos/{id}/share` | 회원 공유 `shared` | 목록과 상세에서 열람 |
| `shared` | `POST /memos/{id}/withdraw` | 나만 보기 `draft` | 다시 404 |

작성자만 상태를 바꿀 수 있습니다. 서비스는 요청한 전이에 필요한 이전 상태를 정합니다. 저장소의 `UPDATE`가 메모 ID, 작성자 ID, 이전 상태가 모두 맞을 때만 반영하므로, 이미 적용된 전이는 409 안내를 반환합니다. 상태 변경 뒤 303으로 상세의 GET을 다시 요청하면 최신 상태를 읽습니다. 그 화면의 새로고침은 조회만 반복합니다.

서버를 한 번 실행한 뒤 Python으로 작성자, 게시판, 공유 상태를 확인할 수 있습니다.

```python
from pathlib import Path
from sqlite3 import connect

uri = Path("member_memo.db").resolve().as_uri() + "?mode=ro"
with connect(uri, uri=True) as db:
    for row in db.execute("""
        SELECT m.title, u.display_name, b.title, m.state
        FROM memos AS m
        JOIN members AS u ON m.author_id = u.id
        JOIN boards AS b ON m.board_id = b.id
        ORDER BY m.id
    """):
        print(row)
```

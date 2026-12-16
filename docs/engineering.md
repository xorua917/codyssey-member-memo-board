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

사용자는 로그인한 뒤 목록에서 메모를 만들고, 상세에서 회원에게 공유합니다. 공유 후 두 번째 계정으로 같은 상세 주소를 열어 본문을 읽을 수 있습니다. 홈과 상단 메뉴는 로그인 여부를, 상세의 변경 버튼은 작성자 여부를 반영합니다. [공통 메뉴](../templates/base.html) · [상세 템플릿](../templates/memo_detail.html)

개발자 관점에서 보호 요청은 `Depends(require_member)`에서 인증한 뒤 라우터와 메모 서비스로 이어집니다. 서비스가 열람·변경 권한을 검사하고, 저장소에서 얻은 값을 `MemoView`로 만들어 반환합니다. 그 값을 받은 라우터가 Jinja2 화면을 렌더링하거나 POST 성공 응답으로 303을 보냅니다. [FastAPI 템플릿 문서](https://fastapi.tiangolo.com/advanced/templates/)

### 로그인부터 로그아웃까지

1. `GET /login`에서 비회원 폼 세션과 CSRF 토큰을 준비합니다. `POST /login`은 폼을 검사한 뒤 계정과 비밀번호를 확인합니다. 실패하면 401과 함께 같은 화면에 안내를 표시합니다. 성공하면 `issue_session()`이 폼 세션을 회원 세션으로 교체하고, 새 쿠키를 설정한 뒤 메모 목록으로 이동합니다. [계정 라우터](../app/routers/accounts.py)
2. 보호 요청에서 `read_browser_session()`이 쿠키의 ID를 해시해 아직 만료되지 않은 세션과 연결된 회원을 조회합니다. `require_member()`가 회원을 확인하지 못하면 `SignInRequired`를 발생시킵니다. 전역 처리기가 `303 /login`을 반환하므로 주소창으로 보호 경로를 열어도 같은 규칙이 적용됩니다. [세션 의존성](../app/auth/sessions.py) · [전역 처리기](../app/main.py)
3. `POST /logout`은 `BrowserSessionRepository.revoke()`로 세션 행을 삭제하고 쿠키의 수명을 0으로 설정합니다. 이후 같은 세션 ID가 도착해도 유효한 행이 없으므로 다시 로그인해야 합니다. [세션 저장소](../app/repositories/browser_sessions.py)

### 세션 저장과 만료

브라우저에는 무작위 세션 ID를 `HttpOnly`·`SameSite=Lax` 쿠키로 보냅니다. DB에는 그 ID의 SHA-256 요약, 폼 토큰, 회원 ID, 만료 시각을 저장합니다.

비회원 폼 세션은 30분, 회원 세션은 발급 후 8시간 동안 유효합니다. 회원가입·로그인·로그아웃과 메모 변경 POST는 세션의 CSRF 토큰을 검사합니다. 비밀번호는 개별 16바이트 솔트로 PBKDF2-HMAC-SHA256을 600,000회 적용해 저장합니다. [OWASP 세션 관리](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) · [OWASP 비밀번호 저장](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)

### 세션과 JWT 비교

| 기준 | 서버 세션 | 서명된 JWT 액세스 토큰 |
| --- | --- | --- |
| 요청 검증 | 무작위 ID로 세션 저장소를 조회합니다. | 서명, 허용 알고리즘, 발급자(`iss`), 대상(`aud`), 만료(`exp`)를 검증합니다. |
| 로그아웃·권한 변경 | 서버에서 세션을 폐기해 다음 요청부터 막습니다. 이 앱은 회원도 함께 조회하므로 DB에서 읽은 권한을 사용할 수 있습니다. | 발급한 토큰은 만료까지 유효할 수 있습니다. 즉시 폐기가 필요하면 폐기 목록을 조회하고, 짧은 수명의 액세스 토큰과 갱신 토큰의 회전을 함께 설계합니다. |
| 서버 확장 | 인스턴스가 공용 저장소를 읽습니다. 네트워크 왕복과 저장소 부하를 고려해야 합니다. | 각 서비스가 검증 키로 독립 검증할 수 있습니다. 키 배포·교체와 서명 검증이 필요하며, 폐기 목록을 두면 공용 조회 비용이 생깁니다. |

메모 공유함은 같은 출처에서 화면과 요청을 처리합니다. SQLite로 세션을 관리하면 로그아웃 직후부터 이전 쿠키를 차단할 수 있어 서버 세션을 선택했습니다. 여러 API가 독립적으로 토큰을 검증해야 하고 짧은 토큰 수명 동안 권한 변경이 지연돼도 되는 환경에서는 JWT를 검토할 수 있습니다. [OWASP 세션 관리](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) · [RFC 8725 JWT 검증](https://www.rfc-editor.org/rfc/rfc8725.html#section-3) · [OWASP REST 인증](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html#jwt)

## 모델과 삭제 정책

```mermaid
erDiagram
    MEMBER ||--o{ MEMO : authors
    BOARD ||--o{ MEMO : contains
    MEMBER o|--o{ BROWSER_SESSION : authenticates
```

- **회원 1:N 메모** · `Member.memos`로 한 회원의 글을 탐색하고 `Memo.author`로 작성자 표시 이름과 작성자 권한을 확인합니다. [회원 모델](../app/models/member.py)
- **게시판 1:N 메모** · `Board.memos`로 게시판의 글을 묶고 `Memo.board`로 글이 속한 게시판을 표시합니다. 상세에서는 제목 아래에 **작성자**와 **게시판**이 나란히 표시됩니다. [게시판 모델](../app/models/board.py) · [상세 화면 캡처](screens/shared-mobile.png)
- 메모가 남아 있으면 `Memo.author_id`와 `Memo.board_id`의 `RESTRICT`가 회원과 게시판의 삭제를 막습니다. 글의 작성자와 게시판 정보를 보존하기 위한 규칙입니다. 삭제 가능한 회원을 제거하면 `BrowserSession.member_id`의 `CASCADE`가 해당 세션을 정리합니다. 모든 SQLite 연결에서 외래 키 검사를 켭니다. [메모 외래 키](../app/models/memo.py) · [세션 외래 키](../app/models/browser_session.py) · [SQLAlchemy SQLite 외래 키 문서](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#foreign-key-support)

### 양방향 연관관계의 주의점

- **순환 참조와 직렬화** · `back_populates`는 한쪽 속성에 연결한 객체를 반대쪽 컬렉션에도 반영합니다. 예를 들어 `memo.author`에 회원을 연결하면 `member.memos`에서 그 메모를 찾을 수 있습니다. ORM 객체를 재귀적으로 직렬화하면 `Member.memos → Memo.author → Member`로 되돌아오며, 비밀번호 해시 같은 내부 필드도 응답에 섞일 수 있습니다. 서비스는 `MemoView.from_record()`에서 `author_name`, `board_slug`, `board_title`처럼 화면에 필요한 값만 꺼냅니다. [메모 서비스](../app/services/memos.py)
- **lazy loading과 N+1** · 기본 `lazy="select"`는 아직 읽지 않은 관계에 접근할 때 필요에 따라 추가 `SELECT`를 실행합니다. 다른 작성자와 게시판을 가진 메모가 많으면 행을 순회하는 동안 쿼리가 늘어납니다. SQLAlchemy 세션을 닫은 뒤 미로딩 관계를 읽으면 `DetachedInstanceError`가 발생할 수 있습니다. [SQLAlchemy 관계 로딩](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html#lazy-loading)
- **현재 조회 정책** · 목록과 단건 조회는 `joinedload(Memo.author)`와 `joinedload(Memo.board)`로 두 단일 관계를 함께 읽고, 세션이 살아 있을 때 `MemoView`로 변환합니다. 임시 SQLite에서 서로 다른 작성자와 게시판을 가진 메모 두 건을 새 세션으로 조회해 같은 `MemoView`를 만들었을 때, 기본 lazy 로딩은 `SELECT` 5회, 저장소의 `joinedload`는 1회였습니다. 향후 회원이나 게시판 여러 개와 그 메모 컬렉션을 함께 조회한다면 `selectinload`로 자식 행을 묶어서 가져오는 방법을 검토할 수 있습니다. [메모 저장소](../app/repositories/memos.py) · [SQLAlchemy Select IN 로딩](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html#select-in-loading)

## 공유 상태와 저장

| 이전 상태 | 요청 | 다음 상태 | 다른 회원의 열람 |
| --- | --- | --- | --- |
| 새 메모 | `POST /memos` | 나만 보기 `draft` | 404 |
| `draft` | `POST /memos/{id}/share` | 회원 공유 `shared` | 목록과 상세에서 열람 |
| `shared` | `POST /memos/{id}/withdraw` | 나만 보기 `draft` | 다시 404 |

작성자만 상태를 바꿀 수 있습니다. 서비스는 요청한 전이에 필요한 이전 상태를 정합니다. 저장소의 `UPDATE`가 메모 ID, 작성자 ID, 이전 상태가 모두 맞을 때만 반영합니다. 두 번 누르거나 오래 열린 화면에서 이미 처리된 전이를 요청하면 갱신 행이 0개이므로 409로 현재 상태를 확인하도록 안내합니다. 성공하면 303으로 상세의 GET을 다시 요청해 최신 공유 상태와 버튼을 표시합니다. 새로고침은 조회만 반복합니다. [전이 검증 테스트](../tests/test_members_and_sharing.py)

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

## 역할 기반 권한 확장

현재는 `require_member()`가 로그인 여부를 확인하고 `MemoService`가 작성자 및 공유 상태를 확인합니다. 예를 들어 운영자에게 **다른 회원이 이미 공유한 메모의 공유 중지** 권한을 추가한다면 다음 순서로 변경합니다. [인증 의존성](../app/auth/sessions.py) · [메모 서비스](../app/services/memos.py)

1. `Member.role`에 `member`와 `moderator`를 두고, 마이그레이션에서 기존 계정을 `member`로 채웁니다. `create_all()`은 기존 테이블에 열을 추가하지 않으므로 스키마 변경이 필요합니다. 회원가입 시 서버가 `member`를 부여하고, 역할 배정은 허용된 운영 절차에서만 처리합니다. [회원 모델](../app/models/member.py) · [DB 초기화](../app/database.py)
2. 운영자 라우터의 `require_role("moderator")`가 `require_member()`에서 받은 회원의 현재 역할을 검사합니다. 비회원은 기존 로그인 경로로 이동하고, 일반 회원이 운영자 경로를 직접 요청하면 403을 반환합니다. [메모 라우터](../app/routers/memos.py)
3. 서비스에서 로그인한 요청자, 대상 메모, 요청한 동작을 함께 검사합니다. 작성자의 기존 상태 전이와 운영자의 공유 중지 규칙을 여기에 둡니다. 현재 `MemoRepository.transition()`은 작성자 ID 조건을 사용하므로, 운영자 전용 갱신은 서비스에서 권한이 확인된 요청에 대해 대상 ID와 `state='shared'` 조건을 함께 사용하도록 추가합니다. 상태가 이미 바뀌었으면 409를 유지합니다. [공유 전이 코드](../app/services/memos.py) · [조건부 갱신](../app/repositories/memos.py)
4. 화면 버튼에도 같은 권한을 반영합니다. 기존 주소를 직접 요청하는 테스트에 비회원, 다른 일반 회원, 작성자, 운영자 조합을 추가합니다. 운영자 조합에서는 공유된 메모의 중지 성공과 비공개 상세의 404를 각각 확인합니다. [상세 템플릿](../templates/memo_detail.html) · [현재 접근 제어 테스트](../tests/test_members_and_sharing.py)

## SSR에서 JSON API로 전환

새 `/api/memos` 라우터에서 폼 입력을 JSON 요청 모델로 받고, `MemoView` 중 공개 필드로 응답 스키마를 만듭니다. 생성은 `201`, 상세와 상태 변경은 최신 값을 담은 `200`을 반환합니다. 비로그인은 `401`, 권한 제한은 `403`, 공개 범위 밖의 상세는 `404`, 이미 처리된 전이는 `409`로 응답합니다. 프런트엔드가 응답을 받아 페이지를 갱신합니다. HTML 폼과 Jinja2를 다루는 라우터 및 응답 형식이 바뀌어도 `MemoService`의 권한·상태 전이 및 `MemoRepository`의 트랜잭션을 그대로 호출할 수 있습니다. [현재 SSR 라우터](../app/routers/memos.py) · [메모 서비스](../app/services/memos.py)

### 쿠키와 토큰

- 같은 출처에서 JSON API를 사용한다면 현재 `HttpOnly` 세션 쿠키와 `browser_sessions` 저장소를 유지할 수 있습니다. JSON 쓰기 요청의 CSRF 토큰은 `Form()` 대신 `X-CSRF-Token` 헤더로 받아 세션 값과 비교합니다. [현재 폼 검증](../app/auth/sessions.py)
- 앱이나 별도 API 클라이언트가 Bearer JWT를 사용한다면 인증 의존성이 `Authorization: Bearer …`의 토큰을 검증해 같은 서비스에 회원 정보를 전달합니다. 객체 권한 검사도 계속 적용합니다. 브라우저에서는 짧은 수명의 액세스 토큰을 메모리에 두고 헤더에 실어 보낼 수 있습니다. 갱신 토큰을 쿠키에 넣는 경우에는 갱신 요청에도 CSRF 검증을 적용합니다. [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725.html#section-3) · [OWASP CSRF 검증](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)

### 브라우저 CORS와 쿠키 속성

프런트엔드가 `http://localhost:5173`, API가 `http://localhost:8000`이면 포트가 달라 서로 다른 출처입니다. 쿠키 방식은 `create_app()`에 `CORSMiddleware`를 등록하고 `allow_origins=["http://localhost:5173"]`, `allow_credentials=True` 및 실제 사용하는 메서드·헤더만 지정합니다. 예를 들어 `GET`·`POST`와 `Content-Type`·`X-CSRF-Token`을 허용하고, 프런트엔드의 `fetch`에는 `credentials: "include"`를 둡니다. 별도 출처의 Bearer 클라이언트라면 허용 헤더에 `Authorization`을 추가합니다. 접근 권한은 서버에서 검증하며, CORS는 브라우저의 응답 접근을 제어합니다. [FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/)

포트가 다른 같은 사이트와 사이트 자체가 다른 배포는 쿠키 조건이 다릅니다. 사이트 간 쿠키 전송이 필요한 배포에서는 `SameSite=None`과 `Secure`를 검토하고 브라우저의 서드파티 쿠키 제한도 확인합니다. [MDN Set-Cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie#samesitesamesite-value)

### 세션과 업무 데이터 저장소

API 서버가 여러 대이고 각자 로컬 SQLite 파일을 사용하면 한 서버에서 발급한 세션을 다른 서버에서 조회할 수 없습니다. 쿠키 세션을 유지하려면 `BrowserSessionRepository`의 조회·저장·폐기를 공유 관계형 DB의 세션 테이블로 옮깁니다. JWT에서 중앙 세션 조회를 줄이는 설계라면 갱신 토큰 회전이나 즉시 폐기 요구에 따라 별도 저장소를 둡니다. 회원·게시판·메모와 공유 상태는 여전히 업무 DB에 저장합니다. PostgreSQL 등으로 옮길 경우 연결 설정, 스키마 마이그레이션, SQLite 전용 등록 쿼리의 변경 범위를 확인합니다. [세션 저장소](../app/repositories/browser_sessions.py) · [DB 연결](../app/database.py) · [회원 등록 쿼리](../app/repositories/members.py)

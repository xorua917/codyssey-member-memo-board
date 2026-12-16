# 메모 공유함

나만 보던 학습 기록을 회원에게 공유하는 메모 게시판입니다. 글을 저장하면 **나만 보기**로 시작하고, 작성자가 **회원에게 공유**를 누르면 로그인한 다른 회원의 목록에도 표시됩니다.

**FastAPI · Jinja2 SSR · SQLAlchemy · SQLite · Python 3.10+**

<!-- codyssey:toc:start -->
[빠른 시작](#빠른-시작) · [두 계정으로 확인](#두-계정으로-확인) · [경로 정책](#경로-정책) · [구조](#구조) · [확장 설계](#확장-설계) · [보너스 과제](#보너스-과제) · [테스트](#테스트)
<!-- codyssey:toc:end -->

![로그인한 작성자의 메모 목록. 메모 카드에 나만 보기 또는 회원 공유 상태와 게시판·작성자가 표시됩니다.](docs/screens/list.png)

## 빠른 시작

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.seed_demo
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### macOS · Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app.seed_demo
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

서버가 시작되면 [http://127.0.0.1:8000](http://127.0.0.1:8000)에 접속합니다. 첫 실행에서 프로젝트에 `member_memo.db`와 기본 게시판 두 개가 생성됩니다. 아래 계정은 로컬 시연용이며, `app.seed_demo`를 실행했을 때 SQLite에 등록됩니다.

| 역할 | ID | 비밀번호 |
| --- | --- | --- |
| 작성자 · 미나 | `demo_mina` | `mina-demo-2026` |
| 읽는 회원 · 준 | `demo_jun` | `jun-demo-2026` |

`app.seed_demo`로 두 계정을 준비한 뒤 서버를 시작합니다. 로그인 화면에서 위 계정으로 접속해 아래 순서대로 공유를 확인할 수 있습니다. 시드 명령을 다시 실행하면 등록된 계정을 재사용합니다. [환경과 저장 위치](docs/engineering.md#실행-환경)

## 두 계정으로 확인

1. **미나**로 로그인해 **새 메모**를 엽니다. 게시판과 분류를 고르고 제목과 내용을 저장하면, 상세의 **공유 범위**에 **나만 보기**가 표시됩니다.
2. 같은 영역에서 **회원에게 공유**를 누릅니다. **회원 공유** 상태와 작성자, 게시판을 확인합니다.
3. 시크릿 창이나 다른 브라우저에서 **준**으로 로그인해 같은 메모를 엽니다. 준은 본문을 읽을 수 있고, 작성자에게는 공유 중지·수정·삭제 동작이 표시됩니다.
4. 미나가 **공유 중지**를 누르면 준의 목록에서 글이 사라집니다. 준이 이전 상세 주소를 다시 열면 찾을 수 없다는 안내가 표시됩니다.

<details>
<summary>작성자와 읽는 회원의 실제 화면 보기</summary>

**작성자 · 나만 보기**

![작성자의 비공개 메모 화면. 제목 아래 공유 범위에 나만 보기와 회원에게 공유 버튼이 있습니다.](docs/screens/draft-owner.png)

**다른 회원 · 회원 공유**

![다른 회원이 같은 메모를 읽는 어두운 테마 화면. 공유 범위가 회원 공유로 표시됩니다.](docs/screens/shared-mobile.png)

</details>

[로그인 전 홈 화면](docs/screens/home.png)

## 경로 정책

| 접근 범위 | 메서드와 경로 | 용도 |
| --- | --- | --- |
| 공개 | `GET /`, `GET /login`, `GET /signup` | 홈, 로그인 폼, 회원가입 폼 |
| 공개 폼 | `POST /login`, `POST /signup` | 계정 검증 및 등록. 폼의 CSRF 토큰 검사 |
| 로그인 | `POST /logout` | DB의 서버 세션 폐기와 쿠키 제거 |
| 로그인 | `GET /memos`, `GET /memos/new`, `POST /memos` | 제목·게시판·내 메모 필터, 작성 |
| 로그인 · 열람 범위 | `GET /memos/{id}` | 작성자 또는 공유 메모를 읽는 회원 |
| 작성자 | `GET/POST /memos/{id}/edit`, `GET/POST /memos/{id}/delete` | 수정, 삭제 확인 및 실행 |
| 작성자 | `POST /memos/{id}/share`, `POST /memos/{id}/withdraw` | 회원 공유를 시작하거나 중지 |

비로그인 요청은 보호 경로에서 `303 /login`으로 이동합니다. 다른 회원의 비공개 메모에는 404, 공유 메모를 변경하려는 요청에는 403을 반환합니다. 저장·수정·삭제·공유의 성공 응답은 303으로 목록 또는 상세를 다시 조회하게 합니다.

### 로그인과 로그아웃

`GET /login`은 비회원 폼 세션과 CSRF 토큰을 준비합니다. `POST /login`은 폼 토큰과 계정을 확인합니다. ID나 비밀번호가 틀리면 같은 폼에 오류를 표시하고 401을 반환합니다. 성공하면 `issue_session()`이 기존 세션을 회원 세션으로 교체하고 새 쿠키와 함께 메모 목록으로 이동시킵니다. `POST /logout`은 DB에서 세션 행을 삭제하고 브라우저의 쿠키를 만료시킵니다. [계정 라우터](app/routers/accounts.py)

로그아웃한 상태에서 브라우저로 `http://127.0.0.1:8000/memos/1/edit`를 직접 열면 로그인 화면으로 이동합니다. 화면에는 **메모를 읽거나 작성하려면 로그인해 주세요.**라고 표시됩니다. 상단 메뉴는 비로그인 상태에서 **회원가입·로그인**, 로그인 상태에서 **메모 목록·새 메모·로그아웃**을 렌더링합니다. 메모 상세의 공유·수정·삭제 버튼은 작성자에게 표시됩니다. [로그인 화면](templates/account_form.html) · [공통 메뉴](templates/base.html) · [상세 템플릿](templates/memo_detail.html)

## 구조

이전 메모 보관함의 SQLAlchemy 세션과 저장소, Jinja2 화면, 메모 작성·수정·삭제 흐름을 기반으로 확장했습니다. [기반 프로젝트 커밋](https://github.com/xorua917/codyssey-memo-board/tree/23453e9aa8dd59ea8fe23f49c26fddd48bb32ad3)

| 폴더 | 역할 |
| --- | --- |
| `app/auth/` | 쿠키와 만료 시각을 확인해 요청한 회원을 식별합니다. [세션 의존성](app/auth/sessions.py) |
| `app/routers/` | 폼을 수신하고 HTTP 리다이렉트와 렌더링을 연결합니다. [메모 라우터](app/routers/memos.py) |
| `app/services/` | 작성자 권한과 공개 범위, 공유 상태 전이를 판단하고 화면용 값을 구성합니다. [메모 서비스](app/services/memos.py) |
| `app/repositories/` | SQLAlchemy 조회와 조건부 갱신, 트랜잭션을 담당합니다. [메모 저장소](app/repositories/memos.py) |
| `app/models/` | SQLite 테이블에 매핑할 필드와 외래 키, 양방향 속성을 선언합니다. [메모 모델](app/models/memo.py) |
| `templates/` | 로그인 여부와 공유 상태에 맞는 메뉴, 라벨, 버튼을 Jinja2 HTML로 보여줍니다. [메모 상세](templates/memo_detail.html) |

### 인증에서 화면까지

**인증과 인가** · `Depends`가 쿠키로 서버 세션을 조회하고 보호 라우터에서 로그인 여부를 확인합니다. 브라우저의 쿠키에는 무작위 세션 ID가 들어갑니다. `Depends(read_browser_session)`은 그 ID의 SHA-256 요약으로 SQLite에서 만료 전인 세션과 연결된 회원을 조회합니다. 메모용 `APIRouter`에 `Depends(require_member)`를 한 번 걸어 새 보호 경로에도 같은 판정을 적용합니다. 회원을 확인할 수 없으면 메모를 조회하거나 변경하기 전에 `SignInRequired`를 처리해 `303 /login`을 반환합니다. [인증 코드](app/auth/sessions.py) · [보호 라우터](app/routers/memos.py) · [예외 처리](app/main.py)

1. 작성자가 **회원에게 공유**를 누르면 `POST /memos/{id}/share`가 들어옵니다. 보호 라우터가 회원을 확인하고 `verify_form()`이 CSRF 토큰을 검사합니다.
2. `MemoService.change_sharing()`이 작성자인지 확인하고 `draft → shared` 전이를 요청합니다. `MemoRepository.transition()`이 메모 ID, 작성자 ID, 이전 상태가 모두 일치할 때만 SQLite 행을 갱신합니다.
3. 성공 응답 `303`을 받은 브라우저가 상세를 다시 GET합니다. 서비스가 `MemoView`를 만들고 Jinja2가 **회원 공유**와 작성자용 **공유 중지** 버튼을 렌더링합니다. 다른 회원에게는 메모를 읽는 화면이 표시됩니다. [두 계정으로 확인](#두-계정으로-확인)

공유를 중지하면 같은 규칙으로 `shared → draft`가 되어 다른 회원의 목록에서 사라지고 직접 접근은 404로 처리됩니다. 두 번 누르거나 다른 탭에서 먼저 처리해 현재 상태가 예상한 이전 상태와 다르면 409를 반환합니다. 작성자 권한과 전이 규칙을 서비스에 두면 화면과 향후 API가 같은 정책을 호출할 수 있고, 검증에서 그 규칙을 독립적으로 확인할 수 있습니다. [상태 전이 코드](app/services/memos.py) · [동시 변경 조건](app/repositories/memos.py) · [공유 통합 테스트](tests/test_members_and_sharing.py)

### 모델 관계와 삭제 정책

| 관계 | ORM 속성 | 설계 이유 |
| --- | --- | --- |
| 회원 → 메모 1:N · 메모 → 회원 N:1 | `Member.memos` ↔ `Memo.author` | 메모 한 건에 작성자 한 명을 연결해 작성자 권한을 확인하고 이름을 표시합니다. [회원 모델](app/models/member.py) |
| 게시판 → 메모 1:N · 메모 → 게시판 N:1 | `Board.memos` ↔ `Memo.board` | 메모를 게시판 단위로 묶고 조회 결과에 게시판 이름을 표시합니다. [게시판 모델](app/models/board.py) |

`relationship(back_populates=…)`는 ORM 세션에서 두 방향의 속성을 연결합니다. 예를 들어 `memo.author`에 회원을 연결하면 `member.memos`에도 반영됩니다. 서비스는 연결된 객체에서 작성자와 게시판 값을 꺼내 `MemoView`로 전달하므로 화면마다 외래 키를 다시 조회할 필요가 없습니다. [메모 관계 선언](app/models/memo.py) · [ERD](docs/engineering.md#모델과-삭제-정책)

`Memo.author_id`와 `Memo.board_id`의 `ON DELETE RESTRICT`는 메모가 남아 있는 회원·게시판 삭제를 막아 작성자와 소속 게시판을 보존합니다. 부모 쪽 `passive_deletes="all"`은 ORM이 메모의 외래 키를 `NULL`로 바꾸는 동작을 건너뛰고 SQLite가 삭제를 판정하게 합니다. 앱은 모든 SQLite 연결에서 `PRAGMA foreign_keys=ON`을 적용합니다. 삭제 가능한 회원을 제거하면 세션의 `ON DELETE CASCADE`가 해당 회원의 세션을 정리합니다. [DB 연결 설정](app/database.py) · [삭제 거부 테스트](tests/test_members_and_sharing.py) · [SQLAlchemy 삭제 정책](https://docs.sqlalchemy.org/en/20/orm/relationship_api.html#sqlalchemy.orm.relationship.params.passive_deletes)

## 확장 설계

### 양방향 연관관계의 주의점

- **직렬화** · ORM 객체 전체를 직렬화하면 `Member.memos → Memo.author → Member`를 반복해서 순회하거나 비밀번호 해시 같은 내부 필드를 노출할 수 있습니다. `MemoView.from_record()`는 화면에 필요한 작성자 이름과 게시판명 등을 골라 담습니다. [화면용 값 변환](app/services/memos.py)
- **조회 비용** · 기본 지연 로딩은 행을 순회할 때 추가 SELECT가 늘어나는 N+1 문제나 세션이 닫힌 뒤의 `DetachedInstanceError`를 일으킬 수 있습니다. 목록과 상세는 `joinedload`로 작성자와 게시판을 함께 읽고, 세션이 열려 있을 때 `MemoView`로 변환합니다. [조회 코드](app/repositories/memos.py) · [SQLAlchemy 관계 로딩](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html#lazy-loading)

### 역할 기반 권한 확장

현재는 라우터의 `require_member()`가 로그인 여부를 판단하고, 서비스가 메모별 작성자와 공개 범위를 확인합니다. 운영자에게 **공유 중지** 권한을 추가할 때는 다음 순서로 확장할 수 있습니다.

1. `Member.role`을 추가하고 기존 계정과 새 가입 계정에 기본 역할 `member`를 부여합니다.
2. 운영자 경로에 `require_role("moderator")`를 연결해 로그인 후 역할을 검사하고, 권한이 없으면 403을 반환합니다.
3. 서비스에 **이미 공유된 메모의 공유 중지** 규칙을 둡니다. SQL에서 대상 ID와 `state='shared'`가 일치할 때만 갱신합니다. 화면에도 같은 권한을 반영하고 직접 요청 테스트에서 403과 상태 변경을 검증합니다. [역할 기반 권한 확장](docs/engineering.md#역할-기반-권한-확장)

### SSR에서 JSON API로 전환

API 라우터에서 HTML 폼을 JSON 입력으로, Jinja2 응답과 303을 JSON 응답으로 바꿉니다. 생성은 201, 인증이 필요한 요청은 401로 응답하고 메모 서비스와 저장소의 작성자 검사, 상태 전이, 조건부 갱신을 재사용합니다. [SSR 라우터와 서비스](docs/engineering.md#ssr에서-json-api로-전환)

- **쿠키 유지** · 같은 출처에서는 쿠키와 `browser_sessions`를 유지하고, JSON 쓰기 요청의 CSRF 토큰을 `X-CSRF-Token` 헤더로 받습니다. 프런트엔드 출처가 따로 있으면 CORS에 출처·메서드·헤더를 명시하고, 쿠키 방식은 `allow_credentials=True`와 브라우저의 `credentials: "include"`를 사용합니다. [FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/)
- **저장소 확장** · 쿠키 세션을 여러 인스턴스에서 공유하려면 공용 DB에 연결해 `BrowserSessionRepository`가 세션을 조회·발급·폐기하게 합니다. Bearer JWT를 선택하면 인증 의존성이 서명과 클레임을 검증하고, 토큰 갱신이나 즉시 폐기가 필요한 경우 해당 정보를 별도로 저장합니다. 메모와 공유 상태는 업무 DB에 계속 저장합니다. [세션 저장소](app/repositories/browser_sessions.py) · [DB 연결](app/database.py)

### 세션과 JWT 비교

| 기준 | 서버 세션 | 서명된 JWT 액세스 토큰 |
| --- | --- | --- |
| 요청 처리 | 쿠키의 ID로 저장소를 조회합니다. 매 요청에서 최신 세션과 회원 정보를 사용할 수 있습니다. | 각 서버가 서명, 발급자, 대상, 만료를 독립적으로 검사할 수 있습니다. 검증 키 배포와 교체가 필요합니다. |
| 로그아웃·권한 변경 | 세션 행을 지우면 다음 요청부터 차단됩니다. 공용 저장소의 지연과 장애에 영향을 받습니다. | 이미 발급한 토큰의 권한 정보는 만료까지 남을 수 있습니다. 즉시 폐기하려면 별도 확인이 필요합니다. |

메모 공유함은 같은 출처에서 Jinja2 화면을 제공하고 로그아웃 시 세션을 즉시 폐기할 수 있어 **서버 세션 방식**을 선택했습니다. [세션과 JWT 비교](docs/engineering.md#세션과-jwt-비교) · [JWT 검증 표준](https://www.rfc-editor.org/rfc/rfc8725.html#section-3) · [OWASP 토큰 폐기 설명](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html#jwt)

Python 3.10.11과 3.12.14에서 테스트했습니다. Python 3.12.14 환경에서는 FastAPI 0.168.1과 SQLAlchemy 2.0.59를 사용했습니다. [지원 환경·ERD·SQLite 조회 예시](docs/engineering.md) · [의존성](requirements.txt)

## 보너스 과제

<!-- codyssey:bonus:start -->
| 보너스 과제 | 구현 결과 | 검증과 상태 |
| --- | --- | --- |
| `G-001` 전역 예외 처리 | 공통 SSR 안내 화면 | VERIFIED · [실패 응답 테스트](tests/test_members_and_sharing.py) |
| `G-002` 검색·필터 | 제목, 게시판, 내 메모 기준 조회 | VERIFIED · [조회 테스트](tests/test_members_and_sharing.py) |
| `G-003` OAuth2 소셜 로그인 | 외부 인증 앱 등록과 콜백 필요 | BLOCKED |
| `G-004` 회원가입·해싱 | PBKDF2-HMAC-SHA256과 개별 솔트 | VERIFIED · [회원가입 테스트](tests/test_members_and_sharing.py) |
| `G-005` 외부 배포 | 배포 대상과 공개 실행 환경 필요 | BLOCKED |
<!-- codyssey:bonus:end -->

## 테스트

```sh
python -m unittest discover -s tests -v
```

[기존 메모 CRUD](tests/test_memo_board.py)와 [회원·공유 통합 테스트](tests/test_members_and_sharing.py)는 임시 SQLite 파일과 로컬 Uvicorn 서버를 사용합니다. 두 회원이 각자 쿠키를 갖고 로그인, 비공개 작성, 공유, 읽기, 공유 중지, 로그아웃을 확인합니다.

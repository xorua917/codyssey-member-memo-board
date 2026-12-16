# 메모 공유함

나만 보던 학습 기록을 회원에게 공유하는 메모 게시판입니다. 글을 저장하면 **나만 보기**로 시작하고, 작성자가 **회원에게 공유**를 누르면 로그인한 다른 회원의 목록에도 표시됩니다.

**FastAPI · Jinja2 SSR · SQLAlchemy · SQLite · Python 3.10+**

<!-- codyssey:toc:start -->
[빠른 시작](#빠른-시작) · [두 계정으로 확인](#두-계정으로-확인) · [경로 정책](#경로-정책) · [구조](#구조) · [보너스 과제](#보너스-과제) · [테스트](#테스트)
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

로그아웃한 상태에서 브라우저로 `http://127.0.0.1:8000/memos/1/edit`를 직접 열면 로그인 화면으로 이동합니다. 로그인하면 상단에 **메모 목록**, **새 메모**, **로그아웃**이 나타납니다. 공유 메모 상세의 변경 버튼은 작성자에게 표시됩니다. [인증과 화면 흐름](docs/engineering.md#로그인부터-로그아웃까지)

## 구조

이전 메모 보관함의 SQLAlchemy 세션과 저장소, Jinja2 화면, 메모 작성·수정·삭제 흐름을 기반으로 확장했습니다. [기반 프로젝트 커밋](https://github.com/xorua917/codyssey-memo-board/tree/23453e9aa8dd59ea8fe23f49c26fddd48bb32ad3)

- **인증과 인가** · `Depends`가 쿠키로 서버 세션을 조회하고 보호 라우터에서 로그인 여부를 확인합니다. 메모 서비스가 작성자와 공유 상태를 대조합니다. 세션 방식은 로그아웃 시 DB의 인증 정보를 즉시 폐기할 수 있어 선택했습니다. [인증 코드](app/auth/sessions.py)
- **연관관계** · 회원 한 명이 메모 여러 개를 작성하고, 게시판 하나에는 메모 여러 개가 속합니다. 메모 카드와 상세가 작성자 이름과 게시판명을 함께 출력합니다. [ORM 모델](app/models/memo.py)
- **상태 변경** · `draft → shared → draft`입니다. 서비스가 작성자 권한을 확인하고, 저장소는 예상한 이전 상태에만 변경을 적용합니다. [공유 로직](app/services/memos.py)
- **실행 환경** · Python 3.10.11과 3.12.14에서 테스트했습니다. 3.12에서는 FastAPI 0.168.1, Uvicorn 0.57.0, SQLAlchemy 2.0.59, Jinja2 3.1.6, python-multipart 0.0.34를 사용했습니다. [의존성](requirements.txt)

[요청 흐름, ERD, 부모 삭제 정책, SQLite 직접 조회](docs/engineering.md)

[양방향 연관관계의 주의점](docs/engineering.md#양방향-연관관계의-주의점) · [역할 기반 권한 확장](docs/engineering.md#역할-기반-권한-확장) · [SSR에서 JSON API로 전환](docs/engineering.md#ssr에서-json-api로-전환) · [세션과 JWT 비교](docs/engineering.md#세션과-jwt-비교)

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

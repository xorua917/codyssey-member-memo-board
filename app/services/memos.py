"""Memo validation, ownership rules, and public sharing transitions."""
from dataclasses import dataclass
from datetime import datetime

from app.database import utc_now
from app.models.board import Board
from app.models.member import Member
from app.models.memo import Memo
from app.problems import PageProblem
from app.repositories.boards import BoardRepository
from app.repositories.memos import MemoRepository

CATEGORIES = ("일상", "학습", "아이디어")
TITLE_LIMIT = 80
BODY_LIMIT = 4_000


@dataclass(frozen=True)
class MemoDraft:
    title: str = ""
    body: str = ""
    category: str = CATEGORIES[0]
    board: str = "study"


@dataclass(frozen=True)
class MemoView:
    id: int
    title: str
    body: str
    category: str
    created_at: datetime
    updated_at: datetime
    board_slug: str
    board_title: str
    author_id: int
    author_name: str
    state: str

    @classmethod
    def from_record(cls, memo: Memo) -> "MemoView":
        return cls(memo.id, memo.title, memo.body, memo.category, memo.created_at, memo.updated_at,
                   memo.board.slug, memo.board.title, memo.author_id, memo.author.display_name, memo.state)

    def as_draft(self) -> MemoDraft:
        return MemoDraft(self.title, self.body, self.category, self.board_slug)


class MemoNotFound(PageProblem):
    """Use the same response for absent and inaccessible private memos."""

    def __init__(self) -> None:
        super().__init__(404, "해당 메모를 찾을 수 없습니다.", "주소를 확인하거나 메모 목록에서 기록을 찾아보세요.")


class InvalidMemo(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("Invalid memo")
        self.errors = errors


def validate_draft(draft: MemoDraft, board: Board | None) -> MemoDraft:
    normalized = MemoDraft(draft.title.strip(), draft.body.strip(), draft.category.strip(), draft.board.strip())
    errors = {}
    if not normalized.title:
        errors["title"] = "제목을 입력해 주세요."
    elif len(normalized.title) > TITLE_LIMIT:
        errors["title"] = f"제목은 {TITLE_LIMIT}자까지 작성할 수 있습니다."
    if not normalized.body:
        errors["body"] = "내용을 입력해 주세요."
    elif len(normalized.body) > BODY_LIMIT:
        errors["body"] = f"내용은 {BODY_LIMIT:,}자까지 작성할 수 있습니다."
    if normalized.category not in CATEGORIES:
        errors["category"] = "목록에서 분류를 선택해 주세요."
    if board is None:
        errors["board"] = "목록에서 게시판을 선택해 주세요."
    if errors:
        raise InvalidMemo(errors)
    return normalized


class MemoService:
    def __init__(self, repository: MemoRepository, boards: BoardRepository) -> None:
        self.repository = repository
        self.boards = boards

    def list(self, member: Member, *, query: str = "", board: str = "", mine: bool = False,
             limit: int | None = None) -> list[MemoView]:
        memos = self.repository.list(member.id, title=query, board=board, mine=mine, limit=limit)
        return [MemoView.from_record(memo) for memo in memos]

    def _require_memo(self, memo_id: int, member: Member, *, owner: bool = False) -> Memo:
        memo = self.repository.get(memo_id)
        if memo is None or (memo.state == "draft" and memo.author_id != member.id):
            raise MemoNotFound
        if owner and memo.author_id != member.id:
            raise PageProblem(403, "작성자만 변경할 수 있습니다", "공유된 메모는 읽을 수 있습니다.")
        return memo

    def get(self, memo_id: int, member: Member, *, owner: bool = False) -> MemoView:
        return MemoView.from_record(self._require_memo(memo_id, member, owner=owner))

    def create(self, draft: MemoDraft, member: Member) -> MemoView:
        board = self.boards.by_slug(draft.board.strip())
        clean = validate_draft(draft, board)
        assert board is not None
        now = utc_now()
        memo = Memo(
            title=clean.title,
            body=clean.body,
            category=clean.category,
            created_at=now,
            updated_at=now,
            author=member,
            board=board,
            state="draft",
        )
        return MemoView.from_record(self.repository.save(memo))

    def update(self, memo_id: int, draft: MemoDraft, member: Member) -> MemoView:
        memo = self._require_memo(memo_id, member, owner=True)
        board = self.boards.by_slug(draft.board.strip())
        clean = validate_draft(draft, board)
        assert board is not None
        memo.title = clean.title
        memo.body = clean.body
        memo.category = clean.category
        memo.board = board
        memo.updated_at = utc_now()
        return MemoView.from_record(self.repository.save(memo))

    def delete(self, memo_id: int, member: Member) -> None:
        self.repository.delete(self._require_memo(memo_id, member, owner=True))

    def change_sharing(self, memo_id: int, member: Member, *, share: bool) -> None:
        """Enforce the same ownership and sharing transition rules for every caller."""
        self._require_memo(memo_id, member, owner=True)
        expected, target = ("draft", "shared") if share else ("shared", "draft")
        if not self.repository.transition(memo_id, member.id, expected, target, utc_now()):
            raise PageProblem(409, "메모의 상태가 바뀌었습니다", "메모를 다시 열어 현재 공유 상태를 확인해 주세요.")

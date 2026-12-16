"""Failures shared by the service and the SSR exception handlers."""


class SignInRequired(Exception):
    """The request has no authenticated member."""


class PageProblem(Exception):
    def __init__(self, status: int, title: str, message: str) -> None:
        super().__init__(title)
        self.status = status
        self.title = title
        self.message = message


class FormExpired(PageProblem):
    def __init__(self) -> None:
        super().__init__(403, "양식을 다시 열어 주세요", "작성 화면을 새로 열고 다시 제출해 주세요.")

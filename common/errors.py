"""서비스가 던지는 예외. 공통 처리(common.api)가 API 응답으로 바꾼다."""

# 입력란에 속하지 않는 오류의 이름
NON_FIELD = "non_field_errors"


class ServiceError(Exception):
    """업무 규칙에 걸렸음을 알리는 예외의 바탕."""


class ValidationFailed(ServiceError):
    """입력이 규칙에 맞지 않는다. 400이 된다."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        super().__init__("validation failed")
        self.errors = errors


class Conflict(ServiceError):
    """지금의 상태에서는 할 수 없는 요청이다. 409가 된다."""

    def __init__(self, code: str, message: str, extra: dict | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.message = message
        self.extra = extra or {}

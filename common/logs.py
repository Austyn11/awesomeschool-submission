"""로그의 형식. 예외의 문구를 쓰지 않고 요청 번호를 붙인다(docs/spec.md 5절 "개인정보").

예외의 문구에는 신청자의 값이 들어 있을 수 있다. PostgreSQL은 제약에 걸린 행 전체를 오류
문구에 싣는다. 그래서 잡히지 않은 오류의 로그에는 예외의 이름, 걸린 제약의 이름, 발생한
위치만 남긴다. 어느 요청이었는지는 요청 번호로 찾는다.
"""

import logging
import traceback
from contextvars import ContextVar

NO_REQUEST = "-"
request_id_var: ContextVar[str] = ContextVar("request_id", default=NO_REQUEST)


class RequestIdFilter(logging.Filter):
    """기록마다 지금 요청의 번호를 붙인다. 요청 밖(작업, 명령)에서는 "-"다."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def _chain(exc: BaseException) -> list[BaseException]:
    """원인이 된 예외부터 마지막 예외까지. 파이썬이 보여 주는 순서와 같다."""
    chain: list[BaseException] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        if current.__cause__ is not None:
            current = current.__cause__
        elif not current.__suppress_context__:
            current = current.__context__
        else:
            current = None
    return list(reversed(chain))


def describe_exception(exc: BaseException) -> str:
    """예외의 이름. DB의 제약에 걸렸으면 제약의 이름을 덧붙인다. 문구는 쓰지 않는다."""
    name = type(exc).__name__
    constraint = getattr(getattr(exc, "diag", None), "constraint_name", None)
    return f"{name} constraint={constraint}" if constraint else name


class SafeFormatter(logging.Formatter):
    """예외를 이름과 호출 경로로만 적는다."""

    def format(self, record: logging.LogRecord) -> str:
        # 다른 핸들러가 먼저 만들어 둔 예외의 글자(문구 포함)를 다시 쓰지 않는다.
        cached = record.exc_text
        record.exc_text = None
        try:
            return super().format(record)
        finally:
            record.exc_text = cached

    def formatException(self, ei) -> str:  # noqa: N802 - logging의 이름
        lines: list[str] = []
        for exc in _chain(ei[1]):
            lines.append("Traceback (most recent call last):")
            # 파일, 줄, 함수만 적는다. 소스의 글자는 싣지 않는다.
            lines.extend(
                f'  File "{frame.filename}", line {frame.lineno}, in {frame.name}'
                for frame in traceback.extract_tb(exc.__traceback__)
            )
            lines.append(describe_exception(exc))
        return "\n".join(lines)

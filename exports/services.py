"""내보내기의 열 구성과 Sheets 내보내기의 실행(docs/spec.md 10절).

CSV와 Sheets가 같은 열과 같은 행을 쓴다. 출력 형식별 처리만 csv.py와 sheets.py에 있다.
"""

from collections.abc import Iterable, Iterator

from django.utils import timezone

from applications.models import Application
from applications.selectors import NOTICE_STATE_LABELS

COLUMNS = (
    "신청 번호",
    "교육",
    "이름",
    "이메일",
    "주소",
    "연락 가능 날짜",
    "상태",
    "안내",
    "접수 시각",
)

# 스프레드시트 프로그램이 수식의 시작으로 읽는 문자. 탭과 줄바꿈은 흔한 우회다.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def guard_formula(value: str) -> str:
    """수식으로 실행될 수 있는 값을 문자열로 읽히게 한다. 앞에 작은따옴표를 붙인다."""
    if value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def export_rows(applications: Iterable[Application]) -> Iterator[list[str]]:
    """신청마다 COLUMNS 순서의 문자열 행을 낸다. 머리 행은 내지 않는다.

    list_applications로 얻은 신청을 받는다(교육과 안내의 상태가 붙어 있다).
    """
    for application in applications:
        created_at = timezone.localtime(application.created_at)
        values = [
            str(application.pk),
            application.course.title,
            application.name,
            application.email,
            application.address,
            application.contact_date.isoformat(),
            application.get_status_display(),
            NOTICE_STATE_LABELS[application.notice_state_value],
            created_at.strftime("%Y-%m-%d %H:%M"),
        ]
        yield [guard_formula(value) for value in values]

"""내보내기 조각(templates/exports/_panel.html)이 쓰는 태그.

조각은 관리자 화면에 값 없이 끼워진다. 필요한 값은 템플릿 문맥의 request와 설정에서
여기서 스스로 구한다.
"""

import calendar
from datetime import date

from django import template
from django.http import QueryDict
from django.urls import reverse
from django.utils import timezone

from exports import services

register = template.Library()

# 기간 버튼. 연락 가능 날짜의 시작을 채우는 지름길이다. None은 전체다.
PERIODS = (("최근 1개월", 1), ("최근 3개월", 3), ("최근 1년", 12), ("전체", None))
DEFAULT_PERIOD_MONTHS = 3


def months_ago(day: date, months: int) -> date:
    """day의 months개월 전. 그 달에 같은 날이 없으면 그 달의 마지막 날이다."""
    year, month_index = divmod(day.year * 12 + day.month - 1 - months, 12)
    month = month_index + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _without_nul(value: str) -> str:
    """NUL을 뺀 값. NUL은 HTML에 둘 수 없다. 목록 화면이 입력란에 되돌려 보여 줄 때와 같다."""
    return value.replace("\x00", "")


def _iso_date_or_blank(value) -> str:
    try:
        return date.fromisoformat(str(value).strip()).isoformat()
    except ValueError:
        return ""


@register.simple_tag
def sheets_configured() -> bool:
    """Sheets 설정이 있는가. 없으면 조각이 버튼을 끄고 이유를 적는다."""
    return services.sheets_configured()


@register.simple_tag
def export_panel(request) -> dict:
    """조각이 그릴 값. 목록의 지금 조건(request.GET)에서 읽는다."""
    params = getattr(request, "GET", None)
    today = timezone.localdate()

    # CSV는 목록의 지금 조건과 정렬을 그대로 따른다. 페이지만 뺀다.
    # 요청에서 읽은 값은 이름과 값 모두 NUL을 빼고 화면에 싣는다.
    csv_url = reverse("api-manage-application-export-csv")
    if params is not None:
        query = QueryDict(mutable=True)
        for name, values in params.lists():
            if name != "page":
                query.setlistdefault(_without_nul(name)).extend(
                    _without_nul(value) for value in values
                )
        if query:
            csv_url = f"{csv_url}?{query.urlencode()}"

    def given(key: str) -> str:
        return _without_nul(params.get(key, "")).strip() if params is not None else ""

    date_from = _iso_date_or_blank(given("contact_date_from"))
    from_list = bool(date_from)
    if not from_list:
        date_from = months_ago(today, DEFAULT_PERIOD_MONTHS).isoformat()

    periods = []
    for label, months in PERIODS:
        start = months_ago(today, months).isoformat() if months else ""
        # 목록의 날짜 조건을 가져온 경우에는 어느 버튼도 고른 것으로 표시하지 않는다.
        pressed = not from_list and months == DEFAULT_PERIOD_MONTHS
        periods.append({"label": label, "start": start, "pressed": pressed})

    return {
        "csv_url": csv_url,
        "create_url": reverse("api-export-create"),
        "course": given("course"),
        "status": given("status"),
        "date_from": date_from,
        "date_to": _iso_date_or_blank(given("contact_date_to")),
        "periods": periods,
    }

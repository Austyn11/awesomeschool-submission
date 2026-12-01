"""관리자 화면. 페이지를 그리는 뷰는 조회만 한다.

데이터를 바꾸는 동작은 화면의 JavaScript가 API(/api/v1/manage/applications/)를 부른다.
여기에는 POST를 받는 뷰가 없다.
"""

from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from accounts.access import StaffRequiredMixin
from applications import selectors
from applications.models import FAILURE_TONE_LABELS, Application, failure_tone_of
from common.errors import ValidationFailed
from courses.models import Course

PAGE_SIZE = 20
# 목록 영역의 조각만 달라는 요청의 헤더. 주소와 쿼리 문자열은 전체 페이지와 같다.
PARTIAL_HEADER = "X-Partial"
PARTIAL_LIST = "list"

FILTER_NAMES = (
    "course",
    "status",
    "contact_date_from",
    "contact_date_to",
    "mail",
    "q",
    "ordering",
)
# 표의 칸. (정렬의 기준, 머리글) 순서대로다. 칸마다 오름차순과 내림차순의 단추를 둔다.
COLUMNS = (
    ("id", "번호"),
    ("course", "교육"),
    ("name", "이름"),
    ("email", "이메일"),
    ("contact_date", "연락 가능 날짜"),
    ("status", "상태"),
    ("mail", "안내 메일"),
    ("created_at", "접수 시각"),
)


def _notice_display(application: Application) -> dict:
    """화면의 "안내 메일" 칸. 값과 문구는 조회 함수의 것을 쓴다. 여기서 다시 계산하지 않는다."""
    state = selectors.notice_state(application)
    tone = failure_tone_of(application.notice_error_kind) if state == "failed" else None
    return {
        "notice_state": state,
        "notice_label": selectors.NOTICE_STATE_LABELS[state],
        "failure_tone": tone,
        "failure_label": FAILURE_TONE_LABELS[tone] if tone else "",
    }


def _url_with(request, **changes) -> str:
    """지금의 쿼리 문자열에서 몇 개만 바꾼 목록의 주소. 값이 None이면 그 이름을 뺀다."""
    query = request.GET.copy()
    for name, value in changes.items():
        query.pop(name, None)
        if value is not None:
            query[name] = value
    encoded = query.urlencode()
    return f"{request.path}?{encoded}" if encoded else request.path


def _columns(request, ordering: str) -> list[dict]:
    """표의 머리글. 칸마다 두 정렬의 주소와, 지금 그 칸으로 정렬 중이면 방향을 준다.

    정렬을 바꾸면 첫 페이지로 간다. 순서가 바뀌면 지금 페이지의 뜻이 없다.
    """
    columns = []
    for field, label in COLUMNS:
        current = {field: "ascending", f"-{field}": "descending"}.get(ordering, "")
        columns.append(
            {
                "label": label,
                "current": current,
                "ascending_url": _url_with(request, ordering=field, page=None),
                "descending_url": _url_with(request, ordering=f"-{field}", page=None),
            }
        )
    return columns


class ApplicationListPageView(StaffRequiredMixin, View):
    def get(self, request):
        errors: dict[str, list[str]] = {}
        try:
            # 조회 조건은 해석하지 않고 그대로 넘긴다. 목록 API, Sheets와 같은 해석을 쓴다.
            applications = selectors.list_applications(request.GET)
        except ValidationFailed as exc:
            # 주소를 손으로 고친 경우다. 빈 목록과 파라미터별 문구를 보여 준다.
            errors = exc.errors
            applications = []

        # 범위를 벗어난 페이지는 마지막으로 유효한 페이지로 맞춘다. 삭제하거나 상태를 바꿔
        # 지금 페이지가 비었을 때 목록을 다시 받으면 그 페이지가 온다.
        page = Paginator(applications, PAGE_SIZE).get_page(request.GET.get("page"))
        rows = [{"application": item, **_notice_display(item)} for item in page.object_list]

        ordering = request.GET.get("ordering", "").strip() or selectors.ORDERING_CHOICES[0]
        context = {
            "page": page,
            "rows": rows,
            "errors": errors,
            "error_list": [message for messages in errors.values() for message in messages],
            "previous_url": (
                _url_with(request, page=page.previous_page_number())
                if page.has_previous()
                else None
            ),
            "next_url": (
                _url_with(request, page=page.next_page_number()) if page.has_next() else None
            ),
            "columns": _columns(request, ordering),
            # 상세에서 돌아올 주소. 필터와 페이지를 그대로 가지고 간다.
            "current_url": request.get_full_path(),
            "status_choices": Application.Status.choices,
            "closed_label": selectors.CLOSED_LABEL,
        }

        status = 400 if errors else 200
        is_partial = request.headers.get(PARTIAL_HEADER) == PARTIAL_LIST
        context["is_partial"] = is_partial
        if is_partial:
            response = render(request, "backoffice/_application_list.html", context, status=status)
        else:
            context.update(
                {
                    # 입력란에 되돌려 보여 줄 값. NUL은 HTML에 둘 수 없어 뺀다.
                    "filters": {
                        name: request.GET.get(name, "").replace("\x00", "") for name in FILTER_NAMES
                    },
                    # 포털의 교육 목록과 같은 교육을 같은 순서로 보여 준다.
                    "courses": Course.objects.in_list_order(timezone.localdate()),
                    # 상태 필터는 보이는 상태다. 저장된 세 상태에 "미처리"가 더 있다.
                    "status_filter_choices": selectors.SHOWN_STATUS_CHOICES,
                    "mail_choices": [
                        (value, selectors.NOTICE_STATE_LABELS[value])
                        for value in selectors.MAIL_FILTERS
                    ],
                }
            )
            response = render(request, "backoffice/application_list.html", context, status=status)
        # 같은 주소가 헤더에 따라 페이지와 조각을 준다. 캐시가 둘을 섞지 않게 한다.
        patch_vary_headers(response, [PARTIAL_HEADER])
        return response


def _list_url_from(request) -> str:
    """상세에서 돌아갈 목록의 주소. 들어올 때의 필터와 페이지를 next로 받아 유지한다.

    같은 사이트의 목록 주소(경로가 정확히 /manage/이고 쿼리 문자열만 붙은 값)만 쓴다.
    상세나 로그아웃 같은 /manage/ 아래의 다른 경로, 바깥 주소는 버리고 목록의 첫 화면으로
    간다.
    """
    list_url = reverse("backoffice:application-list")
    candidate = request.GET.get("next", "")
    is_local = url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    )
    if is_local and urlsplit(candidate).path == list_url:
        return candidate
    return list_url


class ApplicationDetailPageView(StaffRequiredMixin, View):
    def get(self, request, pk):
        try:
            application = selectors.get_application(pk)
        except Application.DoesNotExist:
            # 지운 신청도 없는 데이터다.
            raise Http404 from None

        notices = [
            {"notice": notice, "failure_label": FAILURE_TONE_LABELS.get(notice.failure_tone(), "")}
            for notice in selectors.contact_notices_of(application)
        ]
        tomorrow = timezone.localdate() + timedelta(days=1)
        context = {
            "application": application,
            **_notice_display(application),
            "status_logs": selectors.status_logs_of(application),
            "notices": notices,
            "status_choices": Application.Status.choices,
            "closed_label": selectors.CLOSED_LABEL,
            # 날짜 입력란의 min이다. max는 교육의 마지막 연락 가능 날짜다. 화면의 편의이고
            # 검증은 서비스가 한다.
            "min_contact_date": tomorrow,
            # 모집이 닫혀 고를 날짜가 없는 경우. 입력란을 잠그고 이유를 보여 준다.
            "date_range_is_empty": application.course.last_contact_date() < tomorrow,
            "contact_date_gap_days": settings.CONTACT_DATE_DEADLINE_GAP_DAYS,
            # 큐에 넣지 못해 대기로 남은 수동 요청이 있으면 언제 나가는지를 알려 준다.
            "manual_notice_is_waiting": any(
                row["notice"].kind == "manual" and row["notice"].status == "pending"
                for row in notices
            ),
            "list_url": _list_url_from(request),
        }
        return render(request, "backoffice/application_detail.html", context)

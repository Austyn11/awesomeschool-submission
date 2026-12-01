"""신청을 읽는 조회 함수. 신청의 조회는 이 파일만 한다(AGENTS.md "핵심 원칙").

관리자 화면의 목록, 목록 API, Sheets가 같은 함수를 쓴다. 경로마다 필터의 동작과
안내의 상태가 달라지지 않는다.
"""

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from django.conf import settings
from django.db.models import (
    BooleanField,
    Case,
    Exists,
    ExpressionWrapper,
    F,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Collate
from django.utils import timezone

from common.errors import ValidationFailed

from .models import Application, ApplicationStatusLog, ContactNotice

# 안내의 상태와 화면의 문구(docs/spec.md 8절 "안내의 상태")
NOTICE_STATE_LABELS = {
    "scheduled": "예정",
    "sent": "발송 완료",
    "failed": "실패",
    "missed": "미발송",
}
# 목록의 mail 조건으로 고를 수 있는 값. 칸에 보이는 값 전부다.
MAIL_FILTERS = tuple(NOTICE_STATE_LABELS)
# 정렬의 기준. 목록의 칸마다 하나다. 값은 주소의 ordering에 쓰는 이름이고, 앞에 "-"를
# 붙이면 내림차순이다.
ORDERING_FIELDS = ("id", "course", "name", "email", "contact_date", "status", "mail", "created_at")
# 허용하는 정렬. 첫 값이 기본(최근 접수 순)이다.
ORDERING_CHOICES = (
    "-created_at",
    "created_at",
    *(f"{sign}{field}" for field in ORDERING_FIELDS if field != "created_at" for sign in ("", "-")),
)
# 글자의 순서. DB의 기본 정렬 규칙에 기대지 않는다. 한글은 가나다순, 영문은 대소문자를
# 가리지 않는 순서가 된다.
TEXT_COLLATION = "ko-x-icu"
# 상태와 안내 메일은 글자순이 아니라 뜻의 순서로 늘어놓는다.
STATUS_ORDER = ("received", "reviewing", "completed")
NOTICE_STATE_ORDER = tuple(NOTICE_STATE_LABELS)

# 미처리(docs/spec.md 5절 "미처리"). 저장하는 상태가 아니라 조회할 때 계산하는 값이다.
CLOSED = "closed"
CLOSED_LABEL = "미처리"
# 목록의 status 조건으로 고를 수 있는 값과 문구. 저장된 세 상태에 "미처리"를 더한 "보이는 상태"다.
SHOWN_STATUS_CHOICES = (*Application.Status.choices, (CLOSED, CLOSED_LABEL))
SHOWN_STATUS_VALUES = tuple(value for value, _ in SHOWN_STATUS_CHOICES)

MSG_BAD_ORDERING = "지원하지 않는 정렬입니다."
MSG_BAD_MAIL = "지원하지 않는 안내 조건입니다."
MSG_BAD_STATUS = "지원하지 않는 상태입니다."
MSG_BAD_DATE = "날짜 형식이 올바르지 않습니다."
MSG_BAD_TEXT = "쓸 수 없는 문자가 있습니다."


def with_notice_state(
    queryset: QuerySet[Application], today: date | None = None
) -> QuerySet[Application]:
    """신청마다 안내의 상태를 주석으로 붙인다.

    - notice_state_value: NOTICE_STATE_LABELS의 키 가운데 하나
    - notice_error_kind: 지금 날짜의 기록 가운데 가장 최근 실패한 시도의 오류 종류(없으면 빈 문자열)

    안내의 상태를 정하는 식은 여기 한 곳에만 있다. notice_state()와 목록의 mail 조건이
    이 식을 쓴다. 그래서 필터의 값은 칸에 그 값이 보이는 신청과 정확히 같다.

    지금의 연락 가능 날짜에 대한 기록만 본다. 취소된 기록은 없는 것과 같다.
    값은 저장하지 않는다. 날짜가 지난 대기 기록의 상태를 바꿔 적지 않고 여기서 계산한다.
    """
    today = today or timezone.localdate()

    current = ContactNotice.objects.filter(
        application=OuterRef("pk"), target_date=OuterRef("contact_date")
    ).exclude(status=ContactNotice.Status.CANCELED)

    def has(**conditions) -> Q:
        return Q(Exists(current.filter(**conditions)))

    sent = has(status=ContactNotice.Status.SENT)
    manual_pending = has(kind=ContactNotice.Kind.MANUAL, status=ContactNotice.Status.PENDING)
    auto_pending = has(kind=ContactNotice.Kind.AUTO, status=ContactNotice.Status.PENDING)
    failed = has(status=ContactNotice.Status.FAILED)
    not_completed = ~Q(status=Application.Status.COMPLETED)

    # 실패로 끝난 기록과, 시도가 실패한 채 대기로 남은 기록의 가장 최근 오류다. 한두 번
    # 실패한 채 날짜를 넘긴 자동 안내도 왜 실패했는지를 보여 준다.
    latest_failure = current.exclude(error_kind="").order_by("-id").values("error_kind")[:1]

    # 위에서부터 먼저 맞는 것이 답이다.
    return queryset.annotate(
        notice_state_value=Case(
            # 나갔다.
            When(sent, then=Value("sent")),
            # 보낼 메일이 대기 중이다. 수동 요청은 곧, 자동 안내는 그 날짜에 나간다.
            When(
                manual_pending | (auto_pending & Q(contact_date__gte=today)),
                then=Value("scheduled"),
            ),
            # 보냈어야 하는데 시스템 문제로 나가지 않았다. 시도했으나 실패한 것과, 발송 작업이
            # 돌지 않아 대기인 채 날짜를 넘긴 것이다. 담당자가 직접 다시 보낸다.
            When(failed | (auto_pending & not_completed), then=Value("failed")),
            # 보낼 예약이 없어 나가지 않았다. 수동 발송 없이 완료로 바꿨거나, 날짜 당일이나
            # 그 뒤에 완료를 되돌린 경우다.
            default=Value("missed"),
        ),
        notice_error_kind=Coalesce(Subquery(latest_failure), Value("")),
    )


def with_closed_state(
    queryset: QuerySet[Application], today: date | None = None
) -> QuerySet[Application]:
    """신청마다 미처리 여부(is_closed)와 모집 마감일이 지났는지(is_deadline_passed)를 붙인다.

    완료되지 않은 채 교육의 모집 마감일이 지난 신청이 미처리다. Application.is_closed_on과
    같은 식이다. 값은 저장하지 않는다. 날짜가 바뀌면 조회의 결과가 바뀐다.
    """
    today = today or timezone.localdate()
    # 모집 마감일이 지난 신청은 완료됐어도 날짜와 상태를 고칠 수 없다. 화면이 입력란을 잠그는
    # 데 쓴다.
    passed = Q(course__application_deadline__lt=today)
    closed = ~Q(status=Application.Status.COMPLETED) & passed
    return queryset.annotate(
        is_closed=ExpressionWrapper(closed, output_field=BooleanField()),
        is_deadline_passed=ExpressionWrapper(passed, output_field=BooleanField()),
    )


def status_label(application: Application, today: date | None = None) -> str:
    """화면과 내보내기의 "상태" 문구. 미처리 신청은 저장된 상태 대신 "미처리"다.

    목록이나 get_application으로 얻은 신청은 주석의 값을 쓴다.
    """
    if today is None and hasattr(application, "is_closed"):
        closed = application.is_closed
    else:
        closed = application.is_closed_on(today or timezone.localdate())
    return CLOSED_LABEL if closed else application.get_status_display()


def _given(filters: Mapping[str, Any], key: str) -> Any:
    """필터의 값. 빈 문자열과 None은 주지 않은 것으로 본다."""
    value = filters.get(key)
    if isinstance(value, str):
        value = value.strip()
    return None if value in (None, "") else value


def _has_nul(value: Any) -> bool:
    """PostgreSQL은 문자열의 NUL을 받지 않는다. 쿼리에 넣기 전에 거른다."""
    return isinstance(value, str) and "\x00" in value


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _rank(field: str, values: tuple[str, ...], default: int) -> Case:
    """값의 순서를 숫자로 바꾼다. values에 없는 값은 default다."""
    whens = [When(**{field: value}, then=Value(index)) for index, value in enumerate(values)]
    return Case(*whens, default=Value(default), output_field=IntegerField())


def _ordered(queryset: QuerySet[Application], ordering: str) -> QuerySet[Application]:
    """허용된 정렬 하나를 적용한다. with_notice_state와 with_closed_state가 붙은 쿼리셋을 받는다.

    값이 같을 때는 번호로 순서를 정한다. 페이지 사이에 행이 겹치거나 빠지지 않는다.
    """
    descending = ordering.startswith("-")
    field = ordering.lstrip("-")
    if field in ("name", "email"):
        key = Collate(F(field), TEXT_COLLATION)
    elif field == "course":
        key = Collate(F("course__title"), TEXT_COLLATION)
    elif field == "status":
        # 화면에 보이는 상태의 순서다. 미처리는 저장된 상태와 무관하게 맨 뒤다.
        key = Case(
            When(is_closed=True, then=Value(len(STATUS_ORDER))),
            default=_rank("status", STATUS_ORDER, default=len(STATUS_ORDER)),
            output_field=IntegerField(),
        )
    elif field == "mail":
        key = _rank("notice_state_value", NOTICE_STATE_ORDER, default=len(NOTICE_STATE_ORDER))
    else:
        key = F(field)
    tie_breaker = F("id")
    if descending:
        return queryset.order_by(key.desc(), tie_breaker.desc())
    return queryset.order_by(key.asc(), tie_breaker.asc())


def list_applications(
    filters: Mapping[str, Any] | None = None, *, today: date | None = None
) -> QuerySet[Application]:
    """필터, 검색, 정렬을 적용한 신청의 쿼리셋(docs/spec.md 7절 "목록 조회 파라미터").

    주소의 쿼리 문자열 값을 그대로 받는다(request.GET도 된다). 값의 해석과 검증을 여기서
    한다. 뷰와 시리얼라이저는 조회 조건을 따로 해석하지 않는다. 잘못된 값은 그 파라미터의
    ValidationFailed다. 모르는 키(page 포함)는 무시한다. 페이지는 부르는 쪽이 나눈다.

    결과의 신청에는 교육이 함께 실려 있고 안내의 상태가 주석으로 붙어 있다.
    """
    filters = filters or {}
    errors: dict[str, list[str]] = {}
    queryset = with_notice_state(Application.objects.select_related("course"), today)
    queryset = with_closed_state(queryset, today)

    course = _given(filters, "course")
    if course is not None:
        if _has_nul(course):
            errors["course"] = [MSG_BAD_TEXT]
        else:
            queryset = queryset.filter(course__slug=course)

    status = _given(filters, "status")
    if status is not None:
        # 보이는 상태로 거른다. 미처리 신청은 저장된 상태(접수, 확인중)의 조건에 나오지 않는다.
        if status == CLOSED:
            queryset = queryset.filter(is_closed=True)
        elif status in Application.Status.values:
            queryset = queryset.filter(status=status, is_closed=False)
        else:
            errors["status"] = [MSG_BAD_STATUS]

    for key, lookup in (
        ("contact_date_from", "contact_date__gte"),
        ("contact_date_to", "contact_date__lte"),
    ):
        value = _given(filters, key)
        if value is None:
            continue
        day = _parse_date(value)
        if day is None:
            errors[key] = [MSG_BAD_DATE]
        else:
            queryset = queryset.filter(**{lookup: day})

    query = _given(filters, "q")
    if query is not None:
        if _has_nul(query):
            errors["q"] = [MSG_BAD_TEXT]
        else:
            queryset = queryset.filter(Q(name__icontains=query) | Q(email__icontains=query))

    mail = _given(filters, "mail")
    if mail is not None:
        if mail in MAIL_FILTERS:
            queryset = queryset.filter(notice_state_value=mail)
        else:
            errors["mail"] = [MSG_BAD_MAIL]

    ordering = _given(filters, "ordering") or ORDERING_CHOICES[0]
    if ordering in ORDERING_CHOICES:
        queryset = _ordered(queryset, ordering)
    else:
        errors["ordering"] = [MSG_BAD_ORDERING]

    if errors:
        raise ValidationFailed(errors)
    return queryset


def get_application(application_id: int) -> Application:
    """신청 한 건. 없으면(지운 신청 포함) Application.DoesNotExist다."""
    queryset = with_notice_state(Application.objects.select_related("course"))
    return with_closed_state(queryset).get(pk=application_id)


def status_logs_of(application: Application) -> QuerySet[ApplicationStatusLog]:
    """신청 한 건의 상태 이력. 최근 것이 먼저다. 바꾼 사람이 함께 온다."""
    return application.status_logs.select_related("changed_by").order_by("-id")


def contact_notices_of(application: Application) -> QuerySet[ContactNotice]:
    """신청 한 건의 안내 기록(자동과 수동, 취소 포함). 최근 것이 먼저다. 요청한 담당자가 함께 온다."""
    return application.contact_notices.select_related("requested_by").order_by("-id")


def notice_state(application: Application, today: date | None = None) -> str:
    """안내의 상태 한 값. 화면의 "안내 메일" 칸은 이 값을 쓴다. 문구는 NOTICE_STATE_LABELS다.

    목록이나 get_application으로 얻은 신청은 주석의 값을 그대로 돌려준다. 그렇지 않거나
    날짜를 따로 주면 같은 식으로 한 번 조회한다.
    """
    if today is None and hasattr(application, "notice_state_value"):
        return application.notice_state_value
    queryset = with_notice_state(Application.objects.filter(pk=application.pk), today)
    return queryset.values_list("notice_state_value", flat=True).get()


def contact_notices_due_for_sending(*, now: datetime | None = None) -> QuerySet[ContactNotice]:
    """지금 보낼 안내 기록(docs/spec.md 8절 "발송").

    대기 상태이면서 다음 중 하나다.
    - 수동 요청. 날짜와 시각을 보지 않는다.
    - 자동 안내 가운데 기준 날짜가 오늘이고 지금이 발송 시각(08시) 이후인 것.

    마지막 시도에서 간격(ContactNotice.retry_interval)이 지나지 않은 기록은 빼고 준다.
    날짜가 지난 대기 기록은 여기에 나오지 않고, 상태도 바꾸지 않는다.
    신청의 상태와 지금의 연락 가능 날짜는 발송 직전에 발송 함수가 다시 확인한다.
    """
    now = timezone.localtime(now or timezone.now())
    due = Q(kind=ContactNotice.Kind.MANUAL)
    if now.hour >= settings.CONTACT_NOTICE_SEND_HOUR:
        due |= Q(kind=ContactNotice.Kind.AUTO, target_date=now.date())
    rested = Q(last_attempted_at__isnull=True) | Q(
        last_attempted_at__lte=now - ContactNotice.retry_interval()
    )
    return ContactNotice.objects.filter(due, rested, status=ContactNotice.Status.PENDING).order_by(
        "id"
    )

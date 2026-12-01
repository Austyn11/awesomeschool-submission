"""테스트 데이터를 만드는 공용 함수. 모델이 생길 때마다 함수를 더한다."""

import itertools
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from accounts.models import User
from applications.models import Application, ContactNotice
from courses.models import Course

KST = ZoneInfo("Asia/Seoul")

_numbers = itertools.count(1)


def kst(year: int, month: int, day: int, hour: int = 12, minute: int = 0, second: int = 0):
    """한국 시간의 시각. 테스트가 시각을 고정할 때 쓴다."""
    return datetime(year, month, day, hour, minute, second, tzinfo=KST)


def next_number() -> int:
    return next(_numbers)


def make_user(
    email: str | None = None,
    password: str = "test-password",
    name: str = "담당자",
    is_active: bool = True,
) -> User:
    email = email or f"staff{next_number()}@example.com"
    return User.objects.create_user(email, password, name=name, is_active=is_active)


# make_course가 마감일을 받지 않았음을 알리는 값. None은 "마감일을 비운다"는 뜻으로 남긴다.
DEFAULT_DEADLINE = object()


def make_course(
    slug: str | None = None,
    title: str = "교육",
    application_deadline=DEFAULT_DEADLINE,
    **fields,
) -> Course:
    if application_deadline is DEFAULT_DEADLINE:
        # 마감일은 필수다. 따로 주지 않으면 넉넉히 먼 날로 둔다.
        application_deadline = timezone.localdate() + timedelta(days=120)
    slug = slug or f"course-{next_number()}"
    fields.setdefault("summary", "한 줄 소개")
    fields.setdefault("description", "설명")
    return Course.objects.create(
        slug=slug,
        title=title,
        application_deadline=application_deadline,
        **fields,
    )


def make_closed_course(**fields) -> Course:
    """모집 마감일이 어제인 교육. 이 교육의 완료되지 않은 신청은 미처리다."""
    fields.setdefault("application_deadline", timezone.localdate() - timedelta(days=1))
    return make_course(**fields)


def make_application(
    course: Course | None = None,
    email: str | None = None,
    name: str = "신청자",
    address: str = "서울시 어딘가",
    contact_date=None,
    status: str = "received",
    **fields,
) -> Application:
    """서비스를 거치지 않고 신청을 만든다. 오늘이나 과거의 날짜가 필요한 테스트를 위해서다.

    안내 기록은 만들지 않는다. 필요하면 make_notice로 넣는다.
    """
    fields.setdefault("consented_at", timezone.now())
    return Application.objects.create(
        course=course or make_course(),
        email=email or f"applicant{next_number()}@example.com",
        name=name,
        address=address,
        contact_date=contact_date or timezone.localdate() + timedelta(days=1),
        status=status,
        **fields,
    )


def make_notice(
    application: Application,
    kind: str = "auto",
    status: str = "pending",
    target_date=None,
    requested_by: User | None = None,
    **fields,
) -> ContactNotice:
    return ContactNotice.objects.create(
        application=application,
        kind=kind,
        status=status,
        target_date=target_date or application.contact_date,
        requested_by=requested_by,
        **fields,
    )

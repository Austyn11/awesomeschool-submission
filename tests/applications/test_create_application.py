from datetime import UTC, date, datetime

import pytest
from django.core import mail
from django.utils import timezone

from applications import services
from applications.models import Application, ContactNotice
from applications.services import create_application
from common.errors import ValidationFailed
from tests.factories import make_application, make_course

pytestmark = pytest.mark.django_db


def apply(course, **overrides):
    values = {
        "course_slug": course.slug,
        "name": "김신청",
        "email": "kim@example.com",
        "address": "서울시 중구 1",
        "contact_date": date(2026, 3, 11),
        "consented": True,
    }
    values.update(overrides)
    return create_application(**values)


def errors_of(course, **overrides):
    with pytest.raises(ValidationFailed) as caught:
        apply(course, **overrides)
    return caught.value.errors


def test_create_stores_application_with_consent_time():
    application = apply(make_course(), email=" Kim@Example.com ")

    application.refresh_from_db()
    assert application.status == "received"
    assert application.email == "kim@example.com"
    assert application.name == "김신청"
    assert application.contact_date == date(2026, 3, 11)
    assert application.consented_at == timezone.now()


def test_app01_duplicate_email_is_rejected_case_insensitively():
    course = make_course()
    apply(course, email="A@x.com")

    errors = errors_of(course, email="a@X.com")

    assert errors == {"email": ["이미 이 교육에 진행 중인 신청이 있습니다."]}
    assert Application.objects.count() == 1


def test_app01_same_email_on_another_course_is_accepted():
    apply(make_course())
    apply(make_course())
    assert Application.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_app01_concurrent_duplicates_accept_only_one(run_concurrently):
    course = make_course()

    results = run_concurrently(lambda: apply(course), lambda: apply(course))

    accepted = [result for result in results if isinstance(result, Application)]
    rejected = [result for result in results if isinstance(result, ValidationFailed)]
    assert len(accepted) == 1
    assert len(rejected) == 1
    assert list(rejected[0].errors) == ["email"]
    assert Application.objects.count() == 1
    assert ContactNotice.objects.count() == 1


def test_app02_contact_date_today_or_past_is_rejected():
    course = make_course()
    message = {"contact_date": ["연락 가능 날짜는 내일 이후로 선택해 주세요."]}
    assert errors_of(course, contact_date=date(2026, 3, 10)) == message
    assert errors_of(course, contact_date=date(2026, 3, 9)) == message
    assert Application.objects.count() == 0


def test_app02_contact_date_tomorrow_is_accepted():
    assert apply(make_course(), contact_date=date(2026, 3, 11)).pk


def test_app02_today_is_korean_date(frozen_today):
    # UTC로는 3월 10일 15:30이지만 한국은 3월 11일 00:30이다.
    frozen_today.move_to(datetime(2026, 3, 10, 15, 30, tzinfo=UTC))
    course = make_course()

    assert list(errors_of(course, contact_date=date(2026, 3, 11))) == ["contact_date"]
    assert apply(course, contact_date=date(2026, 3, 12)).pk


def test_app03_missing_or_unpublished_course_is_rejected():
    hidden = make_course(is_published=False)
    message = {"course": ["신청할 수 없는 교육입니다."]}

    assert errors_of(hidden) == message
    assert errors_of(hidden, course_slug="no-such-course") == message
    assert Application.objects.count() == 0


def test_app03_closed_course_is_rejected_as_non_field_error():
    closed = make_course(application_deadline=date(2026, 3, 17))
    assert errors_of(closed) == {"non_field_errors": ["모집이 마감된 교육입니다."]}


def test_app03_course_is_open_on_deadline_day():
    assert apply(make_course(application_deadline=date(2026, 3, 18))).pk


def test_missing_consent_is_rejected():
    errors = errors_of(make_course(), consented=False)
    assert errors == {"consented": ["개인정보 수집·이용에 동의해 주세요."]}


def test_field_errors_are_reported_together():
    course = make_course()
    apply(course)

    errors = errors_of(course, consented=False, contact_date=date(2026, 3, 1))

    assert set(errors) == {"consented", "contact_date", "email"}


def test_mail02_create_schedules_auto_notice_for_contact_date():
    application = apply(make_course(), contact_date=date(2026, 3, 15))

    notice = ContactNotice.objects.get()
    assert notice.application == application
    assert (notice.kind, notice.status) == ("auto", "pending")
    assert notice.target_date == date(2026, 3, 15)
    assert notice.requested_by is None
    assert notice.attempts == 0


def test_mail02_application_and_notice_roll_back_together(monkeypatch):
    def fail(application):
        raise RuntimeError("예약을 맞추지 못함")

    monkeypatch.setattr(services, "_sync_contact_notice", fail)

    with pytest.raises(RuntimeError):
        apply(make_course())

    assert Application.objects.count() == 0
    assert ContactNotice.objects.count() == 0


def test_mail02_create_touches_neither_queue_nor_mail(queued_tasks):
    apply(make_course())
    assert queued_tasks == []
    assert mail.outbox == []


def test_mail03_sync_twice_gives_same_result():
    application = apply(make_course())
    before = list(ContactNotice.objects.values())

    services._sync_contact_notice(application)
    services._sync_contact_notice(application)

    assert list(ContactNotice.objects.values()) == before


def test_app09_contact_date_is_at_most_a_week_before_deadline():
    # 오늘은 2026-03-10이다. 모집 마감이 6월 15일이면 마지막 날짜는 6월 8일이다.
    course = make_course(application_deadline=date(2026, 6, 15))

    apply(course, contact_date=date(2026, 6, 8))

    errors = errors_of(course, email="late@example.com", contact_date=date(2026, 6, 9))
    assert errors == {
        "contact_date": ["연락 가능 날짜는 모집 마감 7일 전인 6월 8일까지 선택해 주세요."]
    }


def test_app09_contact_date_has_no_limit_counted_from_received_date():
    # 접수일부터 세는 한도는 없다. 마감이 멀면 먼 날짜도 고를 수 있다.
    course = make_course(application_deadline=date(2027, 3, 10))

    assert apply(course, contact_date=date(2027, 3, 3)).pk


DUPLICATE = {"email": ["이미 이 교육에 진행 중인 신청이 있습니다."]}


def test_app01_active_application_blocks_reapplying_with_another_date():
    course = make_course()
    apply(course, contact_date=date(2026, 3, 11))

    assert errors_of(course, contact_date=date(2026, 3, 20)) == DUPLICATE
    assert Application.objects.count() == 1


def test_app01_application_due_today_still_blocks_reapplying():
    # 날짜 당일의 신청은 아직 진행 중이다.
    course = make_course()
    make_application(course=course, email="kim@example.com", contact_date=date(2026, 3, 10))

    assert errors_of(course) == DUPLICATE


def test_app01_reapplying_is_accepted_after_the_application_is_closed():
    # 어제가 연락 가능 날짜였고 완료되지 않았다. 종료된 신청이다.
    course = make_course()
    make_application(course=course, email="kim@example.com", contact_date=date(2026, 3, 9))

    again = apply(course)

    assert Application.objects.filter(course=course, email="kim@example.com").count() == 2
    assert ContactNotice.objects.filter(application=again, kind="auto").count() == 1


def test_app01_reapplying_is_accepted_after_the_application_is_completed():
    course = make_course()
    make_application(
        course=course, email="kim@example.com", contact_date=date(2026, 3, 20), status="completed"
    )

    apply(course)

    assert Application.objects.filter(course=course, email="kim@example.com").count() == 2


def test_app01_reapplying_with_the_date_of_a_finished_application_is_rejected():
    # DB의 제약(교육, 이메일, 날짜)에 걸리는 경우다. 500이 아니라 같은 문구로 거절한다.
    course = make_course()
    make_application(
        course=course, email="kim@example.com", contact_date=date(2026, 3, 11), status="completed"
    )

    assert errors_of(course, contact_date=date(2026, 3, 11)) == {
        "email": ["같은 이메일과 연락 가능 날짜로 접수된 신청이 이미 있습니다."]
    }

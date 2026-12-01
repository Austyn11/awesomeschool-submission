from datetime import date

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from applications.models import Application, ApplicationStatusLog, ContactNotice
from tests.factories import make_application, make_course, make_notice, make_user

pytestmark = pytest.mark.django_db


def test_app01_same_course_email_and_contact_date_violates_unique_constraint():
    # 같은 신청이 동시에 두 번 들어오는 것을 DB가 막는다. 내용이 같으면 날짜도 같다.
    course = make_course()
    make_application(course=course, email="kim@example.com", contact_date=date(2026, 3, 12))
    with pytest.raises(IntegrityError), transaction.atomic():
        make_application(course=course, email="kim@example.com", contact_date=date(2026, 3, 12))


def test_app01_same_course_and_email_with_another_date_is_allowed_by_database():
    # 완료된 신청 뒤의 재신청이다. 진행 중인 신청이 하나인지는 서비스가 본다.
    course = make_course()
    make_application(course=course, email="kim@example.com", contact_date=date(2026, 3, 12))
    make_application(course=course, email="kim@example.com", contact_date=date(2026, 3, 13))
    assert Application.objects.count() == 2


@pytest.mark.parametrize(
    ("status", "deadline", "closed"),
    [
        ("received", date(2026, 3, 9), True),
        ("reviewing", date(2026, 3, 9), True),
        # 모집 마감일 당일은 미처리가 아니다.
        ("received", date(2026, 3, 10), False),
        ("received", date(2026, 3, 11), False),
        # 완료된 신청은 모집 마감일이 지나도 미처리가 아니다.
        ("completed", date(2026, 3, 9), False),
    ],
)
def test_app10_closed_means_not_completed_and_deadline_passed(status, deadline, closed):
    # 기준은 교육의 모집 마감일이다. 연락 가능 날짜는 모두 지난 날짜로 둔다.
    course = make_course(application_deadline=deadline)
    application = make_application(course=course, status=status, contact_date=date(2026, 3, 1))
    today = date(2026, 3, 10)

    assert application.is_closed_on(today) is closed
    assert application.is_deadline_passed_on(today) is (deadline < today)
    # 진행 중은 완료도 미처리도 아닌 것이다.
    assert application.is_active_on(today) is (status != "completed" and not closed)


def test_app01_same_email_on_another_course_is_allowed():
    make_application(course=make_course(), email="kim@example.com")
    make_application(course=make_course(), email="kim@example.com")
    assert Application.objects.count() == 2


def test_uppercase_application_email_is_rejected_by_database():
    with pytest.raises(IntegrityError), transaction.atomic():
        make_application(email="Kim@Example.com")


def test_course_with_applications_cannot_be_deleted():
    application = make_application()
    with pytest.raises(ProtectedError):
        application.course.delete()


def test_deleting_application_removes_status_logs_and_notices():
    application = make_application()
    ApplicationStatusLog.objects.create(
        application=application,
        from_status="received",
        to_status="reviewing",
        changed_by=make_user(),
    )
    make_notice(application)

    application.delete()

    assert ApplicationStatusLog.objects.count() == 0
    assert ContactNotice.objects.count() == 0


def test_staff_referenced_by_status_log_cannot_be_deleted():
    staff = make_user()
    ApplicationStatusLog.objects.create(
        application=make_application(),
        from_status="received",
        to_status="reviewing",
        changed_by=staff,
    )
    with pytest.raises(ProtectedError):
        staff.delete()


def test_application_has_no_soft_delete_field():
    names = {field.name for field in Application._meta.get_fields()}
    assert not names & {"deleted", "is_deleted", "deleted_at"}


def test_new_application_defaults_to_received():
    assert make_application().status == Application.Status.RECEIVED == "received"

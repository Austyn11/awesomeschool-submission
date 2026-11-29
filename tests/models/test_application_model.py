import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from applications.models import Application, ApplicationStatusLog, ContactNotice
from tests.factories import make_application, make_course, make_notice, make_user

pytestmark = pytest.mark.django_db


def test_app01_same_course_and_email_violates_unique_constraint():
    course = make_course()
    make_application(course=course, email="kim@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_application(course=course, email="kim@example.com")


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

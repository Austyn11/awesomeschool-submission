import logging
from datetime import date

import pytest

from applications.models import Application, ApplicationStatusLog, ContactNotice
from applications.services import create_application, delete_application, update_application
from tests.factories import make_application, make_course, make_notice

pytestmark = pytest.mark.django_db


def test_data01_delete_removes_application_logs_and_notices(staff):
    application = make_application(contact_date=date(2026, 3, 12))
    make_notice(application)
    make_notice(application, target_date=date(2026, 3, 5), status="sent")
    update_application(application_id=application.pk, actor=staff, changes={"status": "reviewing"})
    assert ApplicationStatusLog.objects.count() == 1

    result = delete_application(application_id=application.pk, actor=staff)

    assert result is None
    assert Application.objects.count() == 0
    assert ApplicationStatusLog.objects.count() == 0
    assert ContactNotice.objects.count() == 0


def test_data01_deleted_application_is_missing_for_update_and_delete(staff):
    application = make_application()
    delete_application(application_id=application.pk, actor=staff)

    with pytest.raises(Application.DoesNotExist):
        update_application(application_id=application.pk, actor=staff, changes={"name": "x"})
    with pytest.raises(Application.DoesNotExist):
        delete_application(application_id=application.pk, actor=staff)


def test_data01_same_email_can_apply_again_after_delete(staff):
    course = make_course()
    values = {
        "course_slug": course.slug,
        "name": "김신청",
        "email": "kim@example.com",
        "address": "서울시 중구 1",
        "contact_date": date(2026, 3, 12),
        "consented": True,
    }
    first = create_application(**values)
    delete_application(application_id=first.pk, actor=staff)

    second = create_application(**values)

    assert second.pk != first.pk
    notice = ContactNotice.objects.get()
    assert (notice.application, notice.status) == (second, "pending")


def test_data01_delete_leaves_other_applications_alone(staff):
    kept = make_application()
    make_notice(kept)
    removed = make_application()
    make_notice(removed)

    delete_application(application_id=removed.pk, actor=staff)

    assert list(Application.objects.all()) == [kept]
    assert ContactNotice.objects.get().application == kept


def test_data02_delete_log_has_only_ids(staff, caplog):
    application = make_application(
        name="김비밀", email="secret@example.com", address="서울시 비밀로 1"
    )
    caplog.set_level(logging.DEBUG)

    delete_application(application_id=application.pk, actor=staff)

    text = caplog.text
    assert f"id={application.pk}" in text
    assert f"by={staff.pk}" in text
    for private in ("김비밀", "secret@example.com", "서울시 비밀로 1"):
        assert private not in text

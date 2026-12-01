from datetime import date

import pytest

from applications import services
from applications.models import Application, ApplicationStatusLog
from applications.services import update_application
from common.errors import ValidationFailed
from tests.factories import kst, make_application, make_course, make_user

pytestmark = pytest.mark.django_db


def update(application, staff, note="", **changes):
    return update_application(
        application_id=application.pk, actor=staff, changes=changes, note=note
    )


def errors_of(application, staff, **changes):
    with pytest.raises(ValidationFailed) as caught:
        update(application, staff, **changes)
    return caught.value.errors


def test_update_changes_name_email_address(staff):
    application = make_application()

    returned = update(
        application, staff, name="박수정", email=" Park@Example.com ", address="부산시 1"
    )

    application.refresh_from_db()
    assert returned == application
    assert (application.name, application.email, application.address) == (
        "박수정",
        "park@example.com",
        "부산시 1",
    )


def test_update_rejects_unknown_fields(staff):
    application = make_application()
    other = make_course()

    with pytest.raises(ValueError):
        update(application, staff, course=other)
    with pytest.raises(ValueError):
        update(application, staff, name="바뀜", consented_at=kst(2020, 1, 1))

    application.refresh_from_db()
    assert application.course != other
    assert application.name == "신청자"


def test_update_of_missing_application_raises_does_not_exist(staff):
    with pytest.raises(Application.DoesNotExist):
        update_application(application_id=999_999, actor=staff, changes={"name": "x"})


def test_update_never_overwrites_consent_time(staff):
    consented_at = kst(2026, 3, 1, 9, 0)
    application = make_application(consented_at=consented_at)

    update(application, staff, name="박수정", status="reviewing")

    application.refresh_from_db()
    assert application.consented_at == consented_at


def test_update_touches_updated_at_only_when_something_changed(staff, frozen_today):
    application = make_application()
    before = application.updated_at

    frozen_today.shift(60)
    update(application, staff, name=application.name, status=application.status)
    application.refresh_from_db()
    assert application.updated_at == before

    update(application, staff, name="박수정")
    application.refresh_from_db()
    assert application.updated_at > before


def test_app01_update_to_email_used_by_another_application_is_rejected(staff):
    course = make_course()
    make_application(course=course, email="taken@example.com")
    application = make_application(course=course, email="mine@example.com")

    errors = errors_of(application, staff, email="Taken@example.com")

    assert errors == {"email": ["이미 이 교육에 신청한 이메일입니다."]}
    application.refresh_from_db()
    assert application.email == "mine@example.com"


def test_app01_update_to_email_used_on_another_course_is_allowed(staff):
    make_application(email="taken@example.com")
    application = make_application(email="mine@example.com")
    update(application, staff, email="taken@example.com")


def test_app01_update_keeping_own_email_is_allowed(staff):
    application = make_application(email="mine@example.com")

    update(application, staff, email="MINE@example.com", name="박수정")

    application.refresh_from_db()
    assert (application.email, application.name) == ("mine@example.com", "박수정")


def test_app02_past_contact_date_does_not_block_other_edits(staff):
    application = make_application(contact_date=date(2026, 3, 9))

    update(
        application, staff, address="부산시 1", status="completed", contact_date=date(2026, 3, 9)
    )

    application.refresh_from_db()
    assert (application.address, application.status) == ("부산시 1", "completed")
    assert application.contact_date == date(2026, 3, 9)


def test_app02_changed_contact_date_must_be_after_today(staff):
    application = make_application(contact_date=date(2026, 3, 20))
    message = {"contact_date": ["연락 가능 날짜는 내일 이후로 선택해 주세요."]}

    assert errors_of(application, staff, contact_date=date(2026, 3, 10)) == message
    assert errors_of(application, staff, contact_date=date(2026, 3, 1)) == message

    update(application, staff, contact_date=date(2026, 3, 11))
    application.refresh_from_db()
    assert application.contact_date == date(2026, 3, 11)


def test_update_reports_field_errors_together_and_changes_nothing(staff):
    course = make_course()
    make_application(course=course, email="taken@example.com")
    application = make_application(course=course)

    errors = errors_of(
        application,
        staff,
        email="taken@example.com",
        contact_date=date(2026, 3, 1),
        name="바뀜",
        status="completed",
    )

    assert set(errors) == {"email", "contact_date"}
    application.refresh_from_db()
    assert (application.name, application.status) == ("신청자", "received")
    assert ApplicationStatusLog.objects.count() == 0


def test_app04_status_change_writes_log(staff):
    application = make_application()

    update(application, staff, status="reviewing", note="전화로 확인함")

    log = ApplicationStatusLog.objects.get()
    assert log.application == application
    assert (log.from_status, log.to_status) == ("received", "reviewing")
    assert log.changed_by == staff
    assert log.note == "전화로 확인함"
    assert log.created_at == kst(2026, 3, 10, 12, 0)
    application.refresh_from_db()
    assert application.status == "reviewing"


def test_app04_same_status_writes_no_log_and_is_not_rejected(staff):
    application = make_application(status="reviewing")

    update(application, staff, name="박수정", status="reviewing", note="메모만")

    application.refresh_from_db()
    assert (application.name, application.status) == ("박수정", "reviewing")
    assert ApplicationStatusLog.objects.count() == 0


def test_app04_status_can_move_in_any_direction(staff):
    application = make_application(status="completed")

    update(application, staff, status="received")
    update(application, staff, status="reviewing")

    pairs = list(ApplicationStatusLog.objects.values_list("from_status", "to_status"))
    assert pairs == [("completed", "received"), ("received", "reviewing")]


def test_app04_status_and_log_roll_back_together(staff, monkeypatch):
    application = make_application()

    def fail(application):
        raise RuntimeError("예약을 맞추지 못함")

    monkeypatch.setattr(services, "_sync_contact_notice", fail)

    with pytest.raises(RuntimeError):
        update(application, staff, status="completed")

    application.refresh_from_db()
    assert application.status == "received"
    assert ApplicationStatusLog.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_app05_concurrent_status_changes_keep_log_chain(run_concurrently):
    staff_a, staff_b = make_user(), make_user()
    application = make_application(status="received")

    results = run_concurrently(
        lambda: update(application, staff_a, status="reviewing"),
        lambda: update(application, staff_b, status="completed"),
    )

    assert all(isinstance(result, Application) for result in results), results
    logs = list(ApplicationStatusLog.objects.order_by("id"))
    assert len(logs) == 2
    assert logs[0].from_status == "received"
    assert logs[1].from_status == logs[0].to_status
    application.refresh_from_db()
    assert application.status == logs[1].to_status


def test_app09_contact_date_limit_counts_from_received_date(staff, frozen_today):
    # 3월 10일에 접수했다. 한도는 고치는 날이 아니라 접수일부터 센다.
    application = make_application()
    frozen_today.move_to(kst(2026, 4, 10))

    update(application, staff, contact_date=date(2026, 6, 8))

    errors = errors_of(application, staff, contact_date=date(2026, 6, 9))
    assert errors == {"contact_date": ["연락 가능 날짜는 접수일부터 90일 이내로 선택해 주세요."]}


def test_app09_other_fields_can_change_when_stored_date_is_beyond_limit(staff):
    # 한도가 생기기 전에 접수된 먼 날짜의 신청도 다른 항목은 고칠 수 있다.
    application = make_application(contact_date=date(2027, 1, 1))

    update(application, staff, address="부산시 1")

    application.refresh_from_db()
    assert application.address == "부산시 1"

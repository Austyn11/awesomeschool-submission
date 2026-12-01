from datetime import date

import pytest

from applications import services
from applications.models import Application, ApplicationStatusLog
from applications.services import update_application
from common.errors import Conflict, ValidationFailed
from tests.factories import kst, make_application, make_closed_course, make_course, make_user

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

    assert errors == {"email": ["이미 이 교육에 진행 중인 신청이 있습니다."]}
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


def test_app02_unchanged_past_contact_date_is_not_checked_again(staff):
    # 연락 가능 날짜가 지난 신청이다. 같은 날짜가 실려 와도 "내일 이후"를 다시 묻지 않는다.
    application = make_application(contact_date=date(2026, 3, 9), status="completed")

    update(application, staff, address="부산시 1", contact_date=date(2026, 3, 9))

    application.refresh_from_db()
    assert application.address == "부산시 1"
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
        status="reviewing",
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


def test_app09_changed_contact_date_is_at_most_a_week_before_deadline(staff, frozen_today):
    # 담당자가 날짜를 옮길 때도 교육의 모집 마감 7일 전까지다. 고치는 날과는 무관하다.
    course = make_course(application_deadline=date(2026, 6, 15))
    application = make_application(course=course, contact_date=date(2026, 5, 1))
    frozen_today.move_to(kst(2026, 4, 10))

    update(application, staff, contact_date=date(2026, 6, 8))

    errors = errors_of(application, staff, contact_date=date(2026, 6, 9))
    assert errors == {
        "contact_date": ["연락 가능 날짜는 모집 마감 7일 전인 6월 8일까지 선택해 주세요."]
    }


def test_app09_other_fields_can_change_when_stored_date_is_beyond_limit(staff):
    # 저장된 날짜가 범위 밖이어도(규칙이 바뀌기 전의 신청) 다른 항목은 고칠 수 있다.
    application = make_application(contact_date=date(2027, 1, 1))

    update(application, staff, address="부산시 1")

    application.refresh_from_db()
    assert application.address == "부산시 1"


YESTERDAY = date(2026, 3, 9)
TODAY = date(2026, 3, 10)
TOMORROW = date(2026, 3, 11)
DUPLICATE = "이미 이 교육에 진행 중인 신청이 있습니다."
SAME_DATE = "같은 이메일과 연락 가능 날짜로 접수된 신청이 이미 있습니다."


def conflict_of(application, staff, **changes):
    with pytest.raises(Conflict) as caught:
        update(application, staff, **changes)
    return caught.value.code


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "바뀜"},
        {"email": "new@example.com"},
        {"address": "부산시 1"},
        {"contact_date": date(2026, 3, 20)},
        {"status": "completed"},
        {"status": "reviewing"},
    ],
)
def test_app10_closed_application_cannot_be_changed(staff, changes):
    application = make_application(course=make_closed_course(), contact_date=YESTERDAY)
    before = Application.objects.filter(pk=application.pk).values().get()

    assert conflict_of(application, staff, **changes) == "application_closed"

    assert Application.objects.filter(pk=application.pk).values().get() == before
    assert not ApplicationStatusLog.objects.exists()


def test_app10_application_due_today_can_still_be_changed(staff):
    application = make_application(contact_date=TODAY)

    update(application, staff, status="completed", address="부산시 1")

    application.refresh_from_db()
    assert (application.status, application.address) == ("completed", "부산시 1")


def test_app10_application_closes_just_after_korean_midnight_of_the_deadline(staff, frozen_today):
    # 모집 마감일 당일까지는 고칠 수 있다.
    course = make_course(application_deadline=TODAY)
    application = make_application(course=course, contact_date=date(2026, 3, 3))
    update(application, staff, address="부산시 1")
    # 한국 시간 3월 11일 00:01. UTC로는 아직 3월 10일이다.
    frozen_today.move_to(kst(2026, 3, 11, 0, 1))

    assert conflict_of(application, staff, status="completed") == "application_closed"


def test_app10_overdue_application_can_be_completed_until_the_deadline(staff):
    # 연락 가능 날짜가 지났어도 모집 마감일 전이면 미처리가 아니다. 담당자가 늦게라도 연락하고
    # 완료로 적을 수 있다. 이것이 연락 가능 날짜를 마감 7일 전까지로 둔 이유다.
    application = make_application(contact_date=YESTERDAY)

    update(application, staff, status="completed", name="박수정")

    application.refresh_from_db()
    assert (application.status, application.name) == ("completed", "박수정")


def test_app10_overdue_application_can_move_its_date_until_the_deadline(staff):
    application = make_application(contact_date=YESTERDAY, status="reviewing")

    update(application, staff, contact_date=TOMORROW)

    application.refresh_from_db()
    assert application.contact_date == TOMORROW


def test_app10_request_that_changes_nothing_on_closed_application_is_not_rejected(staff):
    # 지금과 같은 값만 실린 요청은 고치는 것이 없다. 거부하지 않는다.
    application = make_application(
        course=make_closed_course(), contact_date=YESTERDAY, name="그대로"
    )

    update(application, staff, name="그대로", status="received")


@pytest.mark.parametrize(
    "changes",
    [{"name": "박수정"}, {"email": "park@example.com"}, {"address": "부산시 1"}],
)
def test_app10_completed_application_after_the_deadline_cannot_change_its_contents(staff, changes):
    # 모집 마감일이 지나면 완료된 신청도 내용을 고칠 수 없다. 미처리 신청과 같다.
    application = make_application(
        course=make_closed_course(),
        contact_date=YESTERDAY,
        status="completed",
        name="김완료",
        email="kim@example.com",
        address="서울시 1",
    )

    assert conflict_of(application, staff, **changes) == "deadline_passed"

    application.refresh_from_db()
    assert (application.name, application.email, application.address) == (
        "김완료",
        "kim@example.com",
        "서울시 1",
    )


def test_app10_same_values_on_completed_application_after_the_deadline_are_not_rejected(staff):
    # 지금과 같은 값만 실린 요청은 고치는 것이 없으므로 거절하지 않는다.
    application = make_application(
        course=make_closed_course(), contact_date=YESTERDAY, status="completed", name="김완료"
    )

    update(application, staff, name="김완료", status="completed")

    assert not ApplicationStatusLog.objects.exists()


@pytest.mark.parametrize("status", ["received", "reviewing"])
def test_app10_completed_application_after_the_deadline_cannot_be_reopened(staff, status):
    # 모집 마감일이 지난 신청은 완료됐어도 상태를 되돌릴 수 없다.
    application = make_application(
        course=make_closed_course(), contact_date=YESTERDAY, status="completed"
    )

    assert conflict_of(application, staff, status=status) == "deadline_passed"

    application.refresh_from_db()
    assert application.status == "completed"
    assert not ApplicationStatusLog.objects.exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"contact_date": TOMORROW},
        {"status": "received", "contact_date": TOMORROW},
    ],
)
def test_app10_date_of_completed_application_cannot_change_after_the_deadline(staff, changes):
    # 모집 마감일이 지나면 담당자도 날짜를 고칠 수 없다. 날짜를 옮겨 되돌리는 길도 없다.
    application = make_application(
        course=make_closed_course(), contact_date=YESTERDAY, status="completed"
    )

    assert conflict_of(application, staff, **changes) == "deadline_passed"

    application.refresh_from_db()
    assert (application.status, application.contact_date) == ("completed", YESTERDAY)


def test_app10_date_of_completed_application_can_change_before_the_deadline(staff):
    # 모집 마감일 전에는 완료된 신청의 날짜도 고칠 수 있다.
    application = make_application(contact_date=TODAY, status="completed")

    update(application, staff, contact_date=TOMORROW)

    application.refresh_from_db()
    assert application.contact_date == TOMORROW


def test_app01_reopening_is_rejected_when_another_application_is_active(staff):
    course = make_course()
    done = make_application(
        course=course, email="kim@example.com", contact_date=date(2026, 3, 20), status="completed"
    )
    make_application(course=course, email="kim@example.com", contact_date=date(2026, 3, 25))

    assert errors_of(done, staff, status="received") == {"status": [DUPLICATE]}

    done.refresh_from_db()
    assert done.status == "completed"


def test_app01_reopening_is_accepted_when_the_other_applications_are_completed(staff):
    course = make_course()
    done = make_application(
        course=course, email="kim@example.com", contact_date=date(2026, 3, 20), status="completed"
    )
    make_application(
        course=course, email="kim@example.com", contact_date=YESTERDAY, status="completed"
    )
    make_application(
        course=course, email="kim@example.com", contact_date=date(2026, 3, 21), status="completed"
    )

    update(done, staff, status="received")

    done.refresh_from_db()
    assert done.status == "received"


def test_app01_reopening_is_rejected_when_an_overdue_application_is_not_completed(staff):
    # 연락 가능 날짜가 지난 신청도 모집 마감일 전에는 진행 중이다.
    course = make_course()
    done = make_application(
        course=course, email="kim@example.com", contact_date=date(2026, 3, 20), status="completed"
    )
    make_application(course=course, email="kim@example.com", contact_date=YESTERDAY)

    assert errors_of(done, staff, status="received") == {"status": [DUPLICATE]}


def test_app01_email_can_change_to_one_used_only_by_completed_applications(staff):
    course = make_course()
    make_application(
        course=course, email="taken@example.com", contact_date=YESTERDAY, status="completed"
    )
    make_application(
        course=course, email="taken@example.com", contact_date=date(2026, 3, 30), status="completed"
    )
    application = make_application(course=course, contact_date=TOMORROW)

    update(application, staff, email="taken@example.com")

    application.refresh_from_db()
    assert application.email == "taken@example.com"


def test_app01_completed_application_may_share_email_with_an_active_one(staff):
    # 완료된 신청은 진행 중이 아니다. 진행 중인 신청과 이메일이 같아도 된다.
    course = make_course()
    make_application(course=course, email="taken@example.com", contact_date=TOMORROW)
    done = make_application(course=course, contact_date=date(2026, 3, 20), status="completed")

    update(done, staff, email="taken@example.com")

    done.refresh_from_db()
    assert done.email == "taken@example.com"


def test_app01_email_change_to_same_email_and_date_of_another_is_rejected(staff):
    # DB의 제약(교육, 이메일, 날짜)에 걸리는 경우다. 500이 아니라 이메일 입력란의 400이다.
    course = make_course()
    make_application(
        course=course, email="taken@example.com", contact_date=TOMORROW, status="completed"
    )
    done = make_application(course=course, contact_date=TOMORROW, status="completed")

    assert errors_of(done, staff, email="taken@example.com") == {"email": [SAME_DATE]}


def test_app01_date_change_to_the_date_of_another_application_is_rejected(staff):
    course = make_course()
    make_application(
        course=course, email="kim@example.com", contact_date=date(2026, 3, 20), status="completed"
    )
    done = make_application(
        course=course, email="kim@example.com", contact_date=date(2026, 3, 25), status="completed"
    )

    assert errors_of(done, staff, contact_date=date(2026, 3, 20)) == {"contact_date": [SAME_DATE]}

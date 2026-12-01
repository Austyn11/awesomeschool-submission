from datetime import date

import pytest

from applications.models import failure_tone_of
from applications.selectors import (
    NOTICE_STATE_LABELS,
    get_application,
    list_applications,
    notice_state,
)
from tests.applications.notice_cases import CASE_IDS, NOTICE_CASES, build_case
from tests.factories import make_application, make_notice

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("case", NOTICE_CASES, ids=CASE_IDS)
def test_mail06_notice_state_matches_table(case, staff):
    application = build_case(case, staff)
    expected = case[-1]

    assert notice_state(get_application(application.pk)) == expected
    # 주석이 없는 신청으로 물어도 같은 값이다.
    assert notice_state(application) == expected


@pytest.mark.parametrize("mail", ["scheduled", "sent", "failed", "missed"])
def test_mail06_mail_filters_select_exactly_those_states(mail, staff):
    built = [(build_case(case, staff), case[-1]) for case in NOTICE_CASES]
    expected = {application.pk for application, state in built if state == mail}
    assert expected

    found = {application.pk for application in list_applications({"mail": mail})}

    assert found == expected


def test_mail06_state_is_computed_for_given_today():
    application = make_application(contact_date=date(2026, 3, 11), status="reviewing")
    make_notice(application)

    assert notice_state(application) == "scheduled"
    # 날짜 당일에도 대기 중이면 예정이다.
    assert notice_state(application, today=date(2026, 3, 11)) == "scheduled"
    # 대기인 채 날짜를 넘기면 발송 작업이 돌지 않은 것이다. 실패로 본다.
    assert notice_state(application, today=date(2026, 3, 12)) == "failed"
    # 주석이 붙은 신청이어도 날짜를 주면 그 날짜로 다시 계산한다.
    annotated = get_application(application.pk)
    assert notice_state(annotated, today=date(2026, 3, 12)) == "failed"


def test_mail06_failure_kind_is_annotated_for_failed_rows():
    refused = make_application(contact_date=date(2026, 3, 10))
    make_notice(refused, status="failed", error_kind="SMTPRecipientsRefused")
    broken = make_application(contact_date=date(2026, 3, 10))
    make_notice(broken, status="failed", error_kind="TimeoutError")
    fine = make_application(contact_date=date(2026, 3, 12))
    make_notice(fine, target_date=date(2026, 3, 1), status="failed", error_kind="TimeoutError")

    rows = {application.pk: application for application in list_applications()}

    assert rows[refused.pk].notice_error_kind == "SMTPRecipientsRefused"
    assert failure_tone_of(rows[refused.pk].notice_error_kind) == "address"
    assert failure_tone_of(rows[broken.pk].notice_error_kind) == "error"
    assert rows[fine.pk].notice_error_kind == ""


def test_mail06_labels_cover_all_states():
    assert NOTICE_STATE_LABELS == {
        "scheduled": "예정",
        "sent": "발송 완료",
        "failed": "실패",
        "missed": "미발송",
    }
    # 빈칸은 없다. 값마다 문구가 있다.
    assert all(NOTICE_STATE_LABELS.values())
    assert {case[-1] for case in NOTICE_CASES} == set(NOTICE_STATE_LABELS)


def test_mail06_list_reads_states_in_one_query(staff, django_assert_num_queries):
    for case in NOTICE_CASES[:5]:
        build_case(case, staff)

    with django_assert_num_queries(1):
        states = [notice_state(application) for application in list_applications()]

    assert len(states) == 5


def test_mail06_completing_without_sending_shows_missed_before_and_after_the_date(staff):
    # 수동 발송 없이 완료로 바꾸면 예약이 취소된다. 메일이 나가지 않았다는 사실이 보인다.
    from applications.services import update_application

    application = make_application(contact_date=date(2026, 3, 12))
    make_notice(application)
    assert notice_state(get_application(application.pk)) == "scheduled"

    update_application(application_id=application.pk, actor=staff, changes={"status": "completed"})

    assert notice_state(get_application(application.pk)) == "missed"
    assert notice_state(application, today=date(2026, 3, 13)) == "missed"


def test_mail06_completed_application_with_overdue_pending_record_is_not_failed():
    # 완료된 신청에는 자동 안내를 보내지 않는다. 대기 기록이 남아 있어도 실패가 아니다.
    application = make_application(contact_date=date(2026, 3, 9), status="completed")
    make_notice(application)

    assert notice_state(get_application(application.pk)) == "missed"


def test_mail06_overdue_pending_notice_keeps_the_kind_of_its_failed_attempts():
    # 한두 번 실패한 채 날짜를 넘긴 자동 안내다. 실패로 보이고, 왜 실패했는지도 남아 있다.
    application = make_application(contact_date=date(2026, 3, 9))
    notice = make_notice(application)
    notice.record_failure("SMTPRecipientsRefused")
    assert notice.status == "pending"

    (row,) = list_applications()

    assert row.notice_state_value == "failed"
    assert failure_tone_of(row.notice_error_kind) == "address"

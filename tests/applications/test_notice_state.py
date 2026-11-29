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


@pytest.mark.parametrize("mail", ["missed", "failed"])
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
    assert notice_state(application, today=date(2026, 3, 11)) == "due_today"
    assert notice_state(application, today=date(2026, 3, 12)) == "missed"
    # 주석이 붙은 신청이어도 날짜를 주면 그 날짜로 다시 계산한다.
    annotated = get_application(application.pk)
    assert notice_state(annotated, today=date(2026, 3, 12)) == "missed"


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
        "sent": "발송 완료",
        "due_today": "오늘 발송 예정",
        "scheduled": "예정",
        "failed": "실패",
        "none": "",
        "missed": "미발송",
    }
    assert {case[-1] for case in NOTICE_CASES} == set(NOTICE_STATE_LABELS)


def test_mail06_list_reads_states_in_one_query(staff, django_assert_num_queries):
    for case in NOTICE_CASES[:5]:
        build_case(case, staff)

    with django_assert_num_queries(1):
        states = [notice_state(application) for application in list_applications()]

    assert len(states) == 5

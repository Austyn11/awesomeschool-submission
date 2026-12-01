from datetime import UTC, date, datetime

import pytest

from applications.models import ContactNotice
from applications.selectors import contact_notices_due_for_sending
from tests.factories import kst, make_application, make_notice

pytestmark = pytest.mark.django_db


@pytest.fixture
def notices(staff):
    """기록을 종류별로 하나씩 둔다."""

    def auto(day, status="pending"):
        return make_notice(make_application(contact_date=date(2026, 3, day)), status=status)

    return {
        "auto_today": auto(10),
        "auto_yesterday": auto(9),
        "auto_tomorrow": auto(11),
        "manual": make_notice(
            make_application(contact_date=date(2026, 3, 20)), kind="manual", requested_by=staff
        ),
        "sent": auto(10, "sent"),
        "failed": auto(10, "failed"),
        "canceled": auto(10, "canceled"),
    }


def due(now):
    return list(contact_notices_due_for_sending(now=now))


def test_mail05_auto_notice_is_not_due_before_8(notices):
    assert due(kst(2026, 3, 10, 7, 59, 59)) == [notices["manual"]]


def test_mail05_auto_notice_is_due_from_8(notices):
    assert due(kst(2026, 3, 10, 8, 0, 0)) == [notices["auto_today"], notices["manual"]]


def test_mail05_past_and_future_auto_notices_are_never_due(notices):
    found = due(kst(2026, 3, 10, 23, 59))
    assert notices["auto_yesterday"] not in found
    assert notices["auto_tomorrow"] not in found


def test_mail05_manual_notice_is_due_at_any_time(notices):
    assert notices["manual"] in due(kst(2026, 3, 10, 3, 0))
    assert notices["manual"] in due(kst(2026, 3, 25, 23, 0))


def test_mail05_finished_and_canceled_notices_are_not_due(notices):
    for now in (kst(2026, 3, 10, 3, 0), kst(2026, 3, 10, 12, 0)):
        found = due(now)
        for name in ("sent", "failed", "canceled"):
            assert notices[name] not in found


def test_mail05_send_hour_is_korean_time(notices):
    # UTC 3월 9일 23:00은 한국의 3월 10일 08:00이다.
    assert notices["auto_today"] in due(datetime(2026, 3, 9, 23, 0, tzinfo=UTC))
    assert notices["auto_today"] not in due(datetime(2026, 3, 9, 22, 59, tzinfo=UTC))


def test_mail05_now_defaults_to_current_time(notices, frozen_today):
    frozen_today.move_to(kst(2026, 3, 10, 9, 0))
    assert notices["auto_today"] in list(contact_notices_due_for_sending())


def test_mail05_past_pending_notice_keeps_its_status(notices):
    due(kst(2026, 3, 10, 12, 0))
    notices["auto_yesterday"].refresh_from_db()
    assert notices["auto_yesterday"].status == ContactNotice.Status.PENDING


def test_mail05_notice_attempted_recently_is_not_due_again(notices):
    # 실패한 시도 뒤에는 간격(5분)을 둔다. 밀린 작업이 한꺼번에 돌아도 시도가 연달아
    # 세어지지 않는다.
    attempted = kst(2026, 3, 10, 9, 0, 0)
    ContactNotice.objects.filter(pk=notices["auto_today"].pk).update(
        attempts=1, last_attempted_at=attempted
    )

    assert notices["auto_today"] not in due(kst(2026, 3, 10, 9, 4, 59))
    assert notices["auto_today"] in due(kst(2026, 3, 10, 9, 5, 0))

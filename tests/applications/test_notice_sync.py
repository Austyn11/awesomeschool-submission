"""신청이 바뀌었을 때의 예약(docs/spec.md 8절). 모두 update_application을 거친다."""

from datetime import date

import pytest

from applications.models import ContactNotice
from applications.selectors import get_application, notice_state
from applications.services import update_application
from common.errors import Conflict
from tests.factories import make_application, make_notice

pytestmark = pytest.mark.django_db

MAR_10, MAR_11, MAR_12, MAR_15 = (date(2026, 3, day) for day in (10, 11, 12, 15))


def update(application, staff, **changes):
    return update_application(application_id=application.pk, actor=staff, changes=changes)


def auto_notices(application):
    """자동 안내를 {기준 날짜: 상태}로."""
    rows = ContactNotice.objects.filter(application=application, kind="auto")
    assert len(rows) == len({row.target_date for row in rows})
    return {row.target_date: row.status for row in rows}


def scheduled(contact_date, status="received"):
    application = make_application(contact_date=contact_date, status=status)
    make_notice(application)
    return application


def test_mail03_date_change_before_sending_moves_reservation(staff):
    application = scheduled(MAR_12)

    update(application, staff, contact_date=MAR_15)

    assert auto_notices(application) == {MAR_12: "canceled", MAR_15: "pending"}


def test_mail03_date_change_after_sending_keeps_sent_and_reserves_new_date(staff):
    application = make_application(contact_date=MAR_10)
    make_notice(application, status="sent")

    update(application, staff, contact_date=MAR_15)

    assert auto_notices(application) == {MAR_10: "sent", MAR_15: "pending"}


def test_mail03_returning_to_already_sent_date_reserves_nothing(staff):
    application = make_application(contact_date=MAR_15)
    make_notice(application, target_date=MAR_12, status="sent")
    make_notice(application, target_date=MAR_15, status="pending")

    update(application, staff, contact_date=MAR_12)

    assert auto_notices(application) == {MAR_12: "sent", MAR_15: "canceled"}


def test_mail03_returning_to_canceled_date_revives_single_row(staff):
    application = scheduled(MAR_12)

    update(application, staff, contact_date=MAR_15)
    update(application, staff, contact_date=MAR_12)

    assert auto_notices(application) == {MAR_12: "pending", MAR_15: "canceled"}


def test_mail03_contact_edits_and_reviewing_keep_reservation(staff):
    application = scheduled(MAR_12)
    before = list(ContactNotice.objects.values())

    update(application, staff, name="박수정", email="park@example.com", address="부산시 1")
    update(application, staff, status="reviewing")

    assert list(ContactNotice.objects.values()) == before


def test_mail03_completing_cancels_pending_reservation(staff):
    application = scheduled(MAR_12)

    update(application, staff, status="completed")

    assert auto_notices(application) == {MAR_12: "canceled"}


def test_mail03_reopening_with_future_date_revives_reservation(staff):
    application = scheduled(MAR_11)
    update(application, staff, status="completed")

    update(application, staff, status="reviewing")

    assert auto_notices(application) == {MAR_11: "pending"}


def test_mail03_reopening_on_contact_date_reserves_nothing(staff):
    application = scheduled(MAR_10)
    update(application, staff, status="completed")

    update(application, staff, status="received")

    assert auto_notices(application) == {MAR_10: "canceled"}


def test_mail03_same_day_edit_keeps_todays_pending_reservation(staff):
    application = scheduled(MAR_10)

    update(application, staff, name="박수정", status="reviewing")

    assert auto_notices(application) == {MAR_10: "pending"}


def test_mail03_completing_and_moving_date_together_reserves_nothing(staff):
    application = scheduled(MAR_12)

    update(application, staff, status="completed", contact_date=MAR_15)

    assert auto_notices(application) == {MAR_12: "canceled"}


def test_mail03_sync_leaves_finished_records_alone(staff):
    application = make_application(contact_date=MAR_12)
    make_notice(application, kind="manual", requested_by=staff, status="sent")
    make_notice(application, kind="manual", requested_by=staff, status="failed", attempts=1)
    make_notice(application, target_date=date(2026, 3, 1), status="sent")
    make_notice(application, target_date=date(2026, 3, 2), status="failed", attempts=3)
    before = list(ContactNotice.objects.order_by("id").values())

    update(application, staff, status="completed")
    update(application, staff, status="received", contact_date=MAR_15)

    after = list(ContactNotice.objects.filter(pk__in=[row["id"] for row in before]).values())
    assert after == before


def test_mail03_sync_changes_only_target_date_of_pending_manual_notice(staff):
    application = make_application(contact_date=MAR_12)
    manual = make_notice(application, kind="manual", requested_by=staff, status="pending")
    before = ContactNotice.objects.filter(pk=manual.pk).values().get()

    update(application, staff, status="completed")
    update(application, staff, status="received", name="박수정")
    assert ContactNotice.objects.filter(pk=manual.pk).values().get() == before

    update(application, staff, contact_date=MAR_15)
    after = ContactNotice.objects.filter(pk=manual.pk).values().get()
    assert after == {**before, "target_date": MAR_15}


def test_mail03_pending_manual_notice_follows_date_change(staff):
    # 따라가지 않으면 수동으로 한 통, 새 날짜에 자동으로 한 통이 나간다.
    application = make_application(contact_date=MAR_12)
    make_notice(application, status="canceled")
    manual = make_notice(application, kind="manual", requested_by=staff, status="pending")

    update(application, staff, contact_date=MAR_15)

    manual.refresh_from_db()
    assert (manual.target_date, manual.status) == (MAR_15, "pending")
    assert auto_notices(application) == {MAR_12: "canceled"}
    assert notice_state(get_application(application.pk)) == "scheduled"

    # 다른 수정을 해도, 날짜를 한 번 더 옮겨도 자동 안내는 예약되지 않는다.
    update(application, staff, name="박수정")
    update(application, staff, contact_date=MAR_11)
    manual.refresh_from_db()
    assert manual.target_date == MAR_11
    assert auto_notices(application) == {MAR_12: "canceled"}


def test_mail03_pending_manual_notice_follows_date_change_of_completed_application(staff):
    application = make_application(contact_date=MAR_12, status="completed")
    manual = make_notice(application, kind="manual", requested_by=staff, status="pending")

    update(application, staff, contact_date=MAR_15)

    manual.refresh_from_db()
    assert manual.target_date == MAR_15
    assert notice_state(get_application(application.pk)) == "scheduled"
    assert auto_notices(application) == {}


def test_mail03_date_with_manual_notice_is_not_reserved_again(staff):
    application = make_application(contact_date=MAR_12)
    make_notice(application, status="canceled")
    make_notice(application, kind="manual", requested_by=staff, status="sent")

    update(application, staff, name="박수정")
    update(application, staff, status="completed")
    update(application, staff, status="received")

    assert auto_notices(application) == {MAR_12: "canceled"}


def test_mail03_new_date_after_manual_notice_is_reserved(staff):
    application = make_application(contact_date=MAR_12)
    make_notice(application, status="canceled")
    make_notice(application, kind="manual", requested_by=staff, status="failed", attempts=1)

    update(application, staff, contact_date=MAR_15)

    assert auto_notices(application) == {MAR_12: "canceled", MAR_15: "pending"}


def test_mail03_date_with_pending_manual_notice_is_not_reserved_again(staff):
    # 수동 요청이 아직 대기 중일 때 다른 수정을 해도 자동 예약이 되살아나지 않는다.
    # 되살아나면 수동과 자동이 둘 다 나간다.
    application = make_application(contact_date=MAR_12)
    make_notice(application, status="canceled")
    make_notice(application, kind="manual", requested_by=staff, status="pending")

    update(application, staff, name="박수정")

    assert auto_notices(application) == {MAR_12: "canceled"}


def test_mail03_reopening_after_contact_date_is_refused_and_reserves_nothing(staff):
    # 날짜가 지난 완료 신청은 되돌리면 그 순간 미처리가 된다. 받지 않는다(APP-10).
    application = make_application(contact_date=date(2026, 3, 9), status="completed")

    with pytest.raises(Conflict):
        update(application, staff, status="received")

    assert auto_notices(application) == {}


def test_mail03_reopening_with_a_new_date_after_contact_date_is_refused(staff):
    # 날짜가 지나면 날짜도 고칠 수 없다. 날짜를 옮겨 되돌리는 길이 없다(APP-10).
    application = make_application(contact_date=date(2026, 3, 9), status="completed")

    with pytest.raises(Conflict):
        update(application, staff, status="received", contact_date=MAR_12)

    assert auto_notices(application) == {}

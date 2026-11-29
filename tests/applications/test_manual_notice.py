import logging
import threading
from datetime import date

import pytest
from django.core import mail
from django.db import connection, transaction

from applications.models import Application, ContactNotice
from applications.services import (
    ManualNoticesResult,
    delete_application,
    request_manual_notice,
    request_manual_notices,
    update_application,
)
from common.errors import Conflict, ValidationFailed
from tests.applications.notice_cases import NOTICE_CASES, build_case
from tests.factories import kst, make_application, make_notice, make_user

pytestmark = pytest.mark.django_db

MAR_9, MAR_10, MAR_11 = (date(2026, 3, day) for day in (9, 10, 11))


def request(application, staff, **options):
    return request_manual_notice(application_id=application.pk, actor=staff, **options)


def code_of(application, staff, **options):
    with pytest.raises(Conflict) as caught:
        request(application, staff, **options)
    assert caught.value.message
    return caught.value.code


def manual_notices(application):
    return ContactNotice.objects.filter(application=application, kind="manual")


def test_mail07_request_creates_pending_manual_notice_with_requester(staff):
    application = make_application(contact_date=MAR_9)

    notice = request(application, staff)

    assert ContactNotice.objects.get() == notice
    assert (notice.kind, notice.status) == ("manual", "pending")
    assert notice.requested_by == staff
    assert notice.target_date == MAR_9
    assert notice.attempts == 0


def test_mail07_request_does_not_send_or_enqueue(staff, queued_tasks):
    request(make_application(), staff)
    assert queued_tasks == []
    assert mail.outbox == []


def test_mail07_request_keeps_application_status(staff):
    application = make_application(status="reviewing")
    request(application, staff)
    application.refresh_from_db()
    assert application.status == "reviewing"


def test_mail07_completed_application_can_be_requested(staff):
    application = make_application(status="completed", contact_date=MAR_9)
    assert request(application, staff).status == "pending"


def test_mail07_second_request_while_pending_is_rejected(staff):
    application = make_application()
    request(application, staff)

    assert code_of(application, make_user()) == "notice_pending"
    assert code_of(application, staff, confirm_resend=True) == "notice_pending"
    assert manual_notices(application).count() == 1


def test_mail07_already_sent_requires_confirmation(staff):
    application = make_application(contact_date=MAR_10)
    make_notice(application, status="sent")

    assert code_of(application, staff) == "notice_already_sent"
    assert manual_notices(application).count() == 0

    notice = request(application, staff, confirm_resend=True)
    assert notice.status == "pending"


def test_mail07_sent_for_previous_date_needs_no_confirmation(staff):
    application = make_application(contact_date=MAR_11)
    make_notice(application, target_date=date(2026, 3, 5), status="sent")

    assert request(application, staff).status == "pending"


def test_mail07_daily_limit_is_three_per_application(staff):
    application, other = make_application(), make_application()
    for _ in range(3):
        request(application, staff).record_failure("TimeoutError")

    assert code_of(application, staff) == "notice_limit"
    assert manual_notices(application).count() == 3
    assert request(other, staff).status == "pending"


def test_mail07_daily_limit_counts_requests_regardless_of_result(staff):
    application = make_application()
    request(application, staff).record_success()
    request(application, staff, confirm_resend=True).record_failure("TimeoutError")
    request(application, staff, confirm_resend=True).record_success()

    assert code_of(application, staff, confirm_resend=True) == "notice_limit"


def test_mail07_daily_limit_resets_on_next_korean_day(staff, frozen_today):
    application = make_application()
    frozen_today.move_to(kst(2026, 3, 10, 23, 50))
    for _ in range(3):
        request(application, staff).record_failure("TimeoutError")
    assert code_of(application, staff) == "notice_limit"

    frozen_today.move_to(kst(2026, 3, 11, 0, 0, 1))

    assert request(application, staff).status == "pending"


def test_mail07_rejections_are_checked_in_documented_order(staff):
    # 보내는 중인 요청, 확인 없는 재발송, 하루 한도의 순서다.
    application = make_application(contact_date=MAR_10)
    make_notice(application, status="sent")
    for _ in range(3):
        request(application, staff, confirm_resend=True).record_failure("TimeoutError")

    assert code_of(application, staff) == "notice_already_sent"
    assert code_of(application, staff, confirm_resend=True) == "notice_limit"


@pytest.mark.parametrize("contact_date", [MAR_11, MAR_10, MAR_9], ids=["내일", "오늘", "어제"])
def test_mail07_request_cancels_pending_auto_notice_for_date(staff, contact_date):
    application = make_application(contact_date=contact_date)
    auto = make_notice(application)

    request(application, staff)

    auto.refresh_from_db()
    assert auto.status == "canceled"


def test_mail07_request_leaves_other_auto_notices_alone(staff):
    application = make_application(contact_date=MAR_11)
    sent = make_notice(application, target_date=date(2026, 3, 5), status="sent")
    other = make_application(contact_date=MAR_11)
    others_auto = make_notice(other)

    request(application, staff)

    sent.refresh_from_db()
    others_auto.refresh_from_db()
    assert (sent.status, others_auto.status) == ("sent", "pending")


def test_mail07_canceled_auto_notice_stays_canceled_after_later_edit(staff):
    application = make_application(contact_date=MAR_11)
    auto = make_notice(application)
    request(application, staff).record_failure("TimeoutError")

    update_application(application_id=application.pk, actor=staff, changes={"name": "박수정"})

    auto.refresh_from_db()
    assert auto.status == "canceled"


@pytest.mark.django_db(transaction=True)
def test_mail07_concurrent_requests_create_one_notice(run_concurrently):
    staff_a, staff_b = make_user(), make_user()
    application = make_application()

    results = run_concurrently(
        lambda: request(application, staff_a), lambda: request(application, staff_b)
    )

    created = [result for result in results if isinstance(result, ContactNotice)]
    rejected = [result for result in results if isinstance(result, Conflict)]
    assert len(created) == 1, results
    assert [conflict.code for conflict in rejected] == ["notice_pending"]
    assert manual_notices(application).count() == 1


def test_data01_manual_request_for_deleted_application_raises_does_not_exist(staff):
    application = make_application()
    delete_application(application_id=application.pk, actor=staff)

    with pytest.raises(Application.DoesNotExist):
        request(application, staff)


def test_mail07_bulk_accepts_only_missed_and_failed(staff):
    by_state = {}
    for case in NOTICE_CASES:
        by_state.setdefault(case[-1], build_case(case, staff))
    assert len(by_state) == 6
    before = manual_notices_total()

    result = request_manual_notices(
        application_ids=[*(application.pk for application in by_state.values()), 999_999],
        actor=staff,
    )

    assert result == ManualNoticesResult(requested=2, skipped=5)
    assert manual_notices_total() == before + 2
    for state in ("missed", "failed"):
        newest = manual_notices(by_state[state]).order_by("-id").first()
        assert (newest.status, newest.requested_by) == ("pending", staff)


def manual_notices_total():
    return ContactNotice.objects.filter(kind="manual").count()


def test_mail07_bulk_counts_duplicate_ids_once(staff):
    application = make_application(contact_date=MAR_9)

    result = request_manual_notices(application_ids=[application.pk, application.pk], actor=staff)

    assert result == ManualNoticesResult(requested=1, skipped=0)
    assert manual_notices(application).count() == 1


def test_mail07_bulk_over_limit_is_rejected_whole(staff):
    applications = [make_application(contact_date=MAR_9) for _ in range(101)]
    ids = [application.pk for application in applications]

    with pytest.raises(ValidationFailed) as caught:
        request_manual_notices(application_ids=ids, actor=staff)

    assert caught.value.errors == {"application_ids": ["한 번에 100건까지 요청할 수 있습니다."]}
    assert manual_notices_total() == 0

    result = request_manual_notices(application_ids=ids[:100], actor=staff)
    assert result == ManualNoticesResult(requested=100, skipped=0)


def test_mail07_bulk_continues_after_one_rejection(staff):
    limited = make_application(contact_date=MAR_9)
    for _ in range(3):
        request(limited, staff).record_failure("TimeoutError")
    first, last = make_application(contact_date=MAR_9), make_application(contact_date=MAR_9)

    result = request_manual_notices(application_ids=[first.pk, limited.pk, last.pk], actor=staff)

    assert result == ManualNoticesResult(requested=2, skipped=1)
    assert manual_notices(first).count() == manual_notices(last).count() == 1
    assert manual_notices(limited).count() == 3


def test_mail07_bulk_with_no_ids_requests_nothing(staff):
    assert request_manual_notices(application_ids=[], actor=staff) == ManualNoticesResult(0, 0)


def test_data02_manual_notice_logs_have_only_ids_and_counts(staff, caplog):
    application = make_application(
        name="김비밀", email="secret@example.com", address="서울시 비밀로 1", contact_date=MAR_9
    )
    other = make_application(
        name="이비밀", email="hidden@example.com", address="부산시 비밀로 2", contact_date=MAR_9
    )
    caplog.set_level(logging.DEBUG)

    request(application, staff)
    request_manual_notices(application_ids=[other.pk, application.pk], actor=staff)

    text = caplog.text
    assert f"id={application.pk}" in text
    assert "requested=1 skipped=1" in text
    for private in ("비밀", "secret@example.com", "hidden@example.com"):
        assert private not in text


def test_mail07_manual_sent_notice_also_requires_confirmation(staff):
    application = make_application(contact_date=MAR_9)
    make_notice(application, kind="manual", requested_by=staff, status="sent")

    assert code_of(application, staff) == "notice_already_sent"
    assert request(application, staff, confirm_resend=True).status == "pending"


def test_mail07_pending_request_for_previous_date_still_blocks(staff):
    # 대기 중에 연락 가능 날짜가 바뀌어도 보내는 중인 요청은 하나다.
    application = make_application(contact_date=MAR_11)
    make_notice(application, kind="manual", requested_by=staff, status="pending", target_date=MAR_9)

    assert code_of(application, staff) == "notice_pending"


def test_mail07_daily_limit_is_per_application_not_per_date(staff):
    application = make_application(contact_date=MAR_11)
    for day in (12, 13, 14):
        request(application, staff).record_failure("TimeoutError")
        update_application(
            application_id=application.pk,
            actor=staff,
            changes={"contact_date": date(2026, 3, day)},
        )

    assert code_of(application, staff) == "notice_limit"


@pytest.mark.django_db(transaction=True)
def test_mail07_request_waits_for_sending_in_progress_then_requires_confirmation():
    """발송 작업이 자동 안내를 잡고 보내는 중에 들어온 수동 요청.

    발송이 끝나기를 기다린 뒤 "이미 보낸 신청"으로 거절해야 한다. 기다리지 않으면 확인 없이
    같은 날짜의 안내가 두 번 나간다.
    """
    staff = make_user()
    application = make_application(contact_date=MAR_10)
    auto = make_notice(application)
    holding, release = threading.Event(), threading.Event()
    outcome = {}

    def sender():
        # 발송 작업이 하는 일: 기록의 행을 잠그고, 보내고, 결과를 적는다.
        try:
            with transaction.atomic():
                locked = ContactNotice.objects.select_for_update().get(pk=auto.pk)
                holding.set()
                release.wait(timeout=10)
                locked.record_success()
        finally:
            connection.close()

    def requester():
        try:
            outcome["result"] = request(application, staff)
        except Exception as exc:  # noqa: BLE001 - 예외가 기대하는 결과다
            outcome["result"] = exc
        finally:
            connection.close()

    sending = threading.Thread(target=sender)
    requesting = threading.Thread(target=requester)
    sending.start()
    assert holding.wait(timeout=10)
    requesting.start()
    requesting.join(timeout=1)
    still_waiting = requesting.is_alive()
    release.set()
    sending.join(timeout=10)
    requesting.join(timeout=10)

    assert still_waiting, "수동 요청이 발송이 끝나기를 기다리지 않았다"
    assert isinstance(outcome["result"], Conflict), outcome["result"]
    assert outcome["result"].code == "notice_already_sent"
    assert manual_notices(application).count() == 0
    auto.refresh_from_db()
    assert auto.status == "sent"

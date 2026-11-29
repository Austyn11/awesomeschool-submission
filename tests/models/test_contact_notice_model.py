from datetime import date

import pytest
from django.db import IntegrityError, transaction

from applications.models import FAILURE_TONE_LABELS, ContactNotice, failure_tone_of
from tests.factories import kst, make_application, make_notice, make_user

pytestmark = pytest.mark.django_db


def test_mail01_auto_notice_is_unique_per_application_and_date():
    application = make_application(contact_date=date(2026, 3, 12))
    make_notice(application, status="canceled")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_notice(application)


def test_mail01_auto_notices_for_different_dates_coexist():
    application = make_application(contact_date=date(2026, 3, 12))
    make_notice(application, target_date=date(2026, 3, 12))
    make_notice(application, target_date=date(2026, 3, 13))
    assert ContactNotice.objects.count() == 2


def test_manual_notices_can_repeat_but_only_one_pending():
    application, staff = make_application(), make_user()
    make_notice(application, kind="manual", status="sent", requested_by=staff)
    make_notice(application, kind="manual", status="pending", requested_by=staff)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_notice(application, kind="manual", status="pending", requested_by=staff)


def test_manual_requires_requester_and_auto_forbids_it():
    application, staff = make_application(), make_user()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_notice(application, kind="manual", requested_by=None)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_notice(application, kind="auto", requested_by=staff)


def test_auto_notice_fails_on_third_failure():
    notice = make_notice(make_application())
    assert notice.max_attempts() == 3

    notice.record_failure("SMTPServerDisconnected")
    notice.record_failure("SMTPServerDisconnected")
    notice.refresh_from_db()
    assert (notice.status, notice.attempts) == ("pending", 2)

    notice.record_failure("SMTPServerDisconnected")
    notice.refresh_from_db()
    assert (notice.status, notice.attempts) == ("failed", 3)


def test_manual_notice_fails_on_first_failure():
    notice = make_notice(make_application(), kind="manual", requested_by=make_user())
    assert notice.max_attempts() == 1

    notice.record_failure("TimeoutError")
    notice.refresh_from_db()
    assert (notice.status, notice.attempts) == ("failed", 1)


def test_record_failure_stores_only_error_kind():
    notice = make_notice(make_application())
    now = kst(2026, 3, 10, 8, 0)

    notice.record_failure("SMTPServerDisconnected", now=now)
    notice.refresh_from_db()

    assert notice.error_kind == "SMTPServerDisconnected"
    assert notice.last_attempted_at == now
    assert notice.sent_at is None


def test_record_success_marks_sent():
    notice = make_notice(make_application(), attempts=1, error_kind="TimeoutError")
    now = kst(2026, 3, 10, 8, 10)

    notice.record_success(now=now)
    notice.refresh_from_db()

    assert notice.status == "sent"
    assert notice.sent_at == notice.last_attempted_at == now
    assert notice.attempts == 2
    assert notice.error_kind == ""


def test_failure_tone_separates_address_problems():
    application = make_application()
    refused = make_notice(application, status="failed", error_kind="SMTPRecipientsRefused")
    broken = make_notice(
        application, status="failed", error_kind="TimeoutError", target_date=date(2026, 1, 1)
    )
    pending = make_notice(application, target_date=date(2026, 1, 2))

    assert refused.failure_tone() == "address"
    assert broken.failure_tone() == "error"
    assert pending.failure_tone() is None
    assert failure_tone_of("SMTPRecipientsRefused") == "address"
    assert failure_tone_of("") == "error"
    assert FAILURE_TONE_LABELS == {"address": "주소 확인", "error": "발송 오류"}


def test_notice_stores_no_recipient_or_body():
    names = {field.name for field in ContactNotice._meta.get_fields()}
    assert not names & {"email", "to", "recipient", "body", "subject", "message"}

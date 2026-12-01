"""안내 한 건의 발송(docs/spec.md 8절 "발송", "재시도와 실패", "날짜가 지난 안내")."""

import logging
from datetime import date, timedelta

import pytest
from django.core import mail
from django.db import transaction

from applications.mailing import send_contact_notice
from applications.models import Application, ContactNotice
from applications.services import delete_application, update_application
from tests.factories import kst, make_application, make_course, make_notice
from tests.notifications.conftest import NOW, TODAY

pytestmark = pytest.mark.django_db

YESTERDAY = TODAY - timedelta(days=1)
TOMORROW = TODAY + timedelta(days=1)


def auto_notice(**application_fields) -> ContactNotice:
    """오늘이 연락 가능 날짜인 신청과 그 자동 안내(대기)."""
    application_fields.setdefault("contact_date", TODAY)
    return make_notice(make_application(**application_fields))


def manual_notice(staff, **application_fields) -> ContactNotice:
    application_fields.setdefault("contact_date", TODAY)
    return make_notice(make_application(**application_fields), kind="manual", requested_by=staff)


def stored(notice: ContactNotice) -> dict:
    """DB에 적힌 기록의 값."""
    return ContactNotice.objects.values(
        "status", "attempts", "error_kind", "sent_at", "last_attempted_at", "target_date"
    ).get(pk=notice.pk)


# --- MAIL-01: 같은 안내를 두 번 보내지 않는다 ---


def test_mail01_running_twice_sends_one_mail():
    notice = auto_notice()

    assert send_contact_notice(notice.pk) == "sent"
    assert send_contact_notice(notice.pk) == "skipped"

    assert len(mail.outbox) == 1
    row = stored(notice)
    assert row["status"] == "sent"
    assert row["attempts"] == 1
    assert row["sent_at"] == NOW
    assert row["last_attempted_at"] == NOW
    assert row["error_kind"] == ""


@pytest.mark.django_db(transaction=True)
def test_mail01_concurrent_runs_send_one_mail(run_concurrently, gated_mail):
    notice = auto_notice()

    def first():
        return send_contact_notice(notice.pk)

    def second():
        # 첫 실행이 전송 안에 있을 때(잠금을 쥔 채) 같은 기록을 집는다.
        assert gated_mail.entered.wait(timeout=5)
        try:
            return send_contact_notice(notice.pk)
        finally:
            gated_mail.release.set()

    assert run_concurrently(first, second) == ["sent", "skipped"]
    assert len(mail.outbox) == 1
    assert stored(notice)["attempts"] == 1


@pytest.mark.django_db(transaction=True)
def test_send_does_not_lock_application_row(run_concurrently, gated_mail):
    notice = auto_notice()

    def sending():
        return send_contact_notice(notice.pk)

    def editing():
        assert gated_mail.entered.wait(timeout=5)
        try:
            with transaction.atomic():
                # 신청 행이 잠겨 있으면 기다리지 않고 바로 실패한다.
                row = Application.objects.select_for_update(nowait=True).get(
                    pk=notice.application_id
                )
                row.address = "바뀐 주소"
                row.save(update_fields=["address"])
            return "edited"
        finally:
            gated_mail.release.set()

    assert run_concurrently(sending, editing) == ["sent", "edited"]


@pytest.mark.django_db(transaction=True)
def test_mail01_notice_row_stays_locked_until_result_is_recorded(run_concurrently, gated_mail):
    # 0단계가 넘긴 약속이다. 수동 요청은 이 잠금이 풀리기를 기다린다.
    notice = auto_notice()

    def sending():
        return send_contact_notice(notice.pk)

    def looking():
        assert gated_mail.entered.wait(timeout=5)
        try:
            with transaction.atomic():
                locked = ContactNotice.objects.select_for_update(skip_locked=True)
                during = list(locked.filter(pk=notice.pk).values_list("status", flat=True))
        finally:
            gated_mail.release.set()
        return during

    # 전송 도중에는 잠겨 있어 건너뛴 결과가 비어 있다.
    assert run_concurrently(sending, looking) == ["sent", []]
    assert stored(notice)["status"] == "sent"


def test_mail01_sent_but_unrecorded_is_reported(monkeypatch, caplog):
    # 메일이 나간 뒤에 결과를 적지 못했다. 기록은 대기로 남아 다음 실행이 다시 보낸다.
    # 그 한 번의 중복은 남기되, "아무것도 하지 않았다"로 보고하지 않는다.
    private = ["김비밀", "secret@example.com", "서울시 비밀로 1"]
    notice = auto_notice(name=private[0], email=private[1], address=private[2])

    def broken(self, now=None):
        raise RuntimeError(f"{private[1]} 저장 실패")

    monkeypatch.setattr(ContactNotice, "record_success", broken)

    assert send_contact_notice(notice.pk) == "unrecorded"

    assert len(mail.outbox) == 1
    assert stored(notice)["status"] == "pending"
    ours = [record for record in caplog.records if record.name == "applications.mailing"]
    assert [record.levelno for record in ours] == [logging.ERROR]
    message = ours[0].getMessage()
    assert "unrecorded" in message
    assert "RuntimeError" in message
    assert str(notice.pk) in message
    for record in caplog.records:
        text = f"{record.getMessage()} {record.args!r} {record.exc_info!r}"
        for value in private:
            assert value not in text


# --- MAIL-04: 발송 직전의 확인 ---


@pytest.mark.parametrize("status", ["sent", "failed", "canceled"])
def test_mail04_non_pending_notice_is_left_alone(status):
    notice = make_notice(make_application(contact_date=TODAY), status=status, attempts=2)
    before = stored(notice)

    assert send_contact_notice(notice.pk) == "skipped"

    assert mail.outbox == []
    assert stored(notice) == before


def test_mail04_auto_notice_of_completed_application_is_canceled():
    notice = auto_notice(status="completed")

    assert send_contact_notice(notice.pk) == "canceled"

    assert mail.outbox == []
    row = stored(notice)
    assert row["status"] == "canceled"
    assert row["attempts"] == 0


def test_mail04_auto_notice_for_changed_date_is_left_pending():
    # 조회와 발송 사이에 연락 가능 날짜가 내일로 바뀐 경우다.
    application = make_application(contact_date=TOMORROW)
    notice = make_notice(application, target_date=TODAY)
    before = stored(notice)

    assert send_contact_notice(notice.pk) == "skipped"

    assert mail.outbox == []
    assert stored(notice) == before


def test_mail04_auto_notice_for_another_day_is_left_pending():
    overdue = auto_notice(contact_date=YESTERDAY)
    early = auto_notice(contact_date=TOMORROW)
    before = [stored(overdue), stored(early)]

    assert send_contact_notice(overdue.pk) == "skipped"
    assert send_contact_notice(early.pk) == "skipped"

    assert mail.outbox == []
    assert [stored(overdue), stored(early)] == before
    assert before[0]["status"] == "pending"


def test_mail04_today_is_the_korean_date(frozen_now):
    # 한국 시간 3월 11일 00:30은 UTC로 3월 10일이다.
    frozen_now.move_to(kst(2026, 3, 11, 0, 30))
    notice = auto_notice(contact_date=TOMORROW)

    assert send_contact_notice(notice.pk) == "sent"


def test_mail04_given_now_decides_today():
    notice = auto_notice(contact_date=TOMORROW)
    now = kst(2026, 3, 11, 8, 0)

    assert send_contact_notice(notice.pk, now=now) == "sent"
    assert stored(notice)["sent_at"] == now


def test_mail04_manual_notice_ignores_status_and_date(staff):
    # 완료된 신청이고, 기준 날짜는 지났고, 연락 가능 날짜와도 다르다.
    application = make_application(contact_date=TOMORROW, status="completed")
    notice = make_notice(application, kind="manual", requested_by=staff, target_date=YESTERDAY)

    assert send_contact_notice(notice.pk) == "sent"

    assert len(mail.outbox) == 1
    assert stored(notice)["status"] == "sent"


# --- MAIL-05: 재시도와 실패 ---


def test_mail05_auto_notice_fails_after_three_attempts(failing_mail, frozen_now):
    notice = auto_notice()

    # 정기 실행의 주기(10분)마다 한 번씩 시도한다.
    assert send_contact_notice(notice.pk) == "retry"
    assert stored(notice)["status"] == "pending"
    assert stored(notice)["attempts"] == 1
    frozen_now.move_to(kst(2026, 3, 10, 9, 10))
    assert send_contact_notice(notice.pk) == "retry"
    assert stored(notice)["status"] == "pending"
    assert stored(notice)["attempts"] == 2
    frozen_now.move_to(kst(2026, 3, 10, 9, 20))
    assert send_contact_notice(notice.pk) == "failed"

    row = stored(notice)
    assert row["status"] == "failed"
    assert row["attempts"] == 3
    assert row["sent_at"] is None
    assert row["last_attempted_at"] == kst(2026, 3, 10, 9, 20)
    # 실패로 끝난 기록은 다시 집어도 보내지 않는다.
    assert send_contact_notice(notice.pk) == "skipped"
    assert stored(notice)["attempts"] == 3


def test_mail05_auto_notice_is_sent_on_a_later_attempt(failing_mail, monkeypatch, frozen_now):
    notice = auto_notice()
    assert send_contact_notice(notice.pk) == "retry"

    monkeypatch.undo()
    frozen_now.move_to(kst(2026, 3, 10, 9, 10))

    assert send_contact_notice(notice.pk) == "sent"
    row = stored(notice)
    assert row["status"] == "sent"
    assert row["attempts"] == 2
    assert row["error_kind"] == ""
    assert len(mail.outbox) == 1


def test_mail05_piled_up_runs_count_one_attempt(failing_mail, frozen_now):
    # 워커가 멈춘 동안 쌓인 작업이 한꺼번에 돈다. 같은 기록을 몇 초 사이에 세 번 집어도
    # 시도는 한 번이다. 메일 서버의 잠깐의 오류로 세 번이 다 소진되지 않는다.
    notice = auto_notice()

    assert send_contact_notice(notice.pk) == "retry"
    frozen_now.move_to(kst(2026, 3, 10, 9, 0, 2))
    assert send_contact_notice(notice.pk) == "skipped"
    frozen_now.move_to(kst(2026, 3, 10, 9, 4, 59))
    assert send_contact_notice(notice.pk) == "skipped"

    row = stored(notice)
    assert row["status"] == "pending"
    assert row["attempts"] == 1

    frozen_now.move_to(kst(2026, 3, 10, 9, 5))
    assert send_contact_notice(notice.pk) == "retry"
    assert stored(notice)["attempts"] == 2


def test_mail05_manual_notice_fails_after_one_attempt(staff, failing_mail):
    notice = manual_notice(staff)

    assert send_contact_notice(notice.pk) == "failed"

    row = stored(notice)
    assert row["status"] == "failed"
    assert row["attempts"] == 1


def test_mail_server_timeout_is_recorded_as_failure(failing_mail):
    failing_mail[0] = TimeoutError("timed out")
    notice = auto_notice()

    assert send_contact_notice(notice.pk) == "retry"

    row = stored(notice)
    assert row["error_kind"] == "TimeoutError"
    assert row["status"] == "pending"


def test_mail05_long_exception_name_is_cut_and_still_counted(failing_mail):
    # 오류 종류의 칸은 100자다. 긴 이름이 저장에서 실패하면 시도 횟수가 오르지 않는다.
    failing_mail[0] = type("E" * 150, (Exception,), {})()
    notice = auto_notice()

    assert send_contact_notice(notice.pk) == "retry"

    row = stored(notice)
    assert row["attempts"] == 1
    assert row["error_kind"] == "E" * 100


def test_mail05_empty_recipient_is_a_failed_attempt():
    notice = auto_notice()
    Application.objects.filter(pk=notice.application_id).update(email="")

    assert send_contact_notice(notice.pk) == "retry"

    assert mail.outbox == []
    row = stored(notice)
    assert row["status"] == "pending"
    assert row["attempts"] == 1
    assert row["error_kind"] == "MailNotSent"


# --- DATA-02: 로그와 오류 기록 ---


def test_data02_failure_stores_only_exception_name(failing_mail, caplog, frozen_now):
    caplog.set_level(logging.DEBUG)
    private = ["김비밀", "secret@example.com", "서울시 비밀로 1"]
    notice = auto_notice(name=private[0], email=private[1], address=private[2])

    for minute in (0, 10, 20):
        frozen_now.move_to(kst(2026, 3, 10, 9, minute))
        send_contact_notice(notice.pk)

    assert stored(notice)["error_kind"] == "SMTPRecipientsRefused"
    ours = [record for record in caplog.records if record.name == "applications.mailing"]
    assert len(ours) == 3
    for record in caplog.records:
        text = f"{record.getMessage()} {record.args!r} {record.exc_info!r}"
        for value in private:
            assert value not in text
    # 번호와 결과는 남는다.
    assert str(notice.pk) in ours[-1].getMessage()
    assert "SMTPRecipientsRefused" in ours[-1].getMessage()


def test_data02_success_log_has_ids_only(caplog):
    caplog.set_level(logging.DEBUG)
    notice = auto_notice(name="김비밀", email="secret@example.com", address="서울시 비밀로 1")

    send_contact_notice(notice.pk)

    assert "sent" in caplog.text
    for value in ("김비밀", "secret@example.com", "서울시 비밀로 1"):
        assert value not in caplog.text


# --- 그 밖 ---


def test_notice_of_deleted_application_ends_without_error(staff):
    notice = auto_notice()
    delete_application(application_id=notice.application_id, actor=staff)

    assert send_contact_notice(notice.pk) == "skipped"
    assert send_contact_notice(999_999) == "skipped"
    assert mail.outbox == []


def test_mail_uses_current_application_values(staff):
    notice = auto_notice(name="옛 이름", email="old@example.com")
    update_application(
        application_id=notice.application_id,
        actor=staff,
        changes={"name": "새 이름", "email": "new@example.com"},
    )

    assert send_contact_notice(notice.pk) == "sent"

    message = mail.outbox[0]
    assert message.to == ["new@example.com"]
    assert "새 이름" in message.body
    assert "옛 이름" not in message.body


def test_mail_text_has_course_and_name_and_no_today():
    course = make_course(title="Python & Django 입문", summary="웹 서비스를 <처음> 만든다")
    notice = auto_notice(course=course, name="홍길동", contact_date=date(2026, 3, 10))

    send_contact_notice(notice.pk)

    message = mail.outbox[0]
    html = message.alternatives[0][0]
    assert message.alternatives[0][1] == "text/html"
    assert message.subject == "[Python & Django 입문] 교육 안내"
    for expected in ("홍길동", "Python & Django 입문", "웹 서비스를 <처음> 만든다"):
        assert expected in message.body
    # HTML 본문은 값을 이스케이프한다.
    assert "홍길동" in html
    assert "Python &amp; Django 입문" in html
    assert "&lt;처음&gt;" in html
    for text in (message.subject, message.body, html):
        assert "오늘" not in text
    # 보내는 주소가 답장을 받지 못한다. 답장하라고 안내하지 않는다.
    for text in (message.body, html):
        assert "발신 전용" in text
        assert "답장해 주세요" not in text


def test_unexpected_error_is_not_raised_and_notice_stays_pending(monkeypatch, caplog):
    notice = auto_notice(email="secret@example.com")

    def broken(*args, **kwargs):
        raise RuntimeError("secret@example.com 처리 실패")

    monkeypatch.setattr("applications.mailing._check_before_sending", broken)

    assert send_contact_notice(notice.pk) == "skipped"

    assert stored(notice)["status"] == "pending"
    assert "RuntimeError" in caplog.text
    assert "secret@example.com" not in caplog.text


def test_mail_tells_received_date_and_application_deadline():
    # 오늘은 2026-03-10이다. 접수한 날과 그 교육의 모집 마감일을 함께 알린다.
    course = make_course(title="파이썬 입문", application_deadline=date(2026, 6, 15))
    notice = auto_notice(course=course, contact_date=date(2026, 3, 10))

    send_contact_notice(notice.pk)

    message = mail.outbox[0]
    for text in (message.body, message.alternatives[0][0]):
        assert "신청하신 교육에 대해 안내해 드립니다." in text
        assert "2026년 3월 10일" in text
        assert "2026년 6월 15일" in text
    assert "접수일: 2026년 3월 10일" in message.body
    assert "모집 마감일: 2026년 6월 15일" in message.body

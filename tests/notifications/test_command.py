"""관리 명령 send_contact_notices. 큐를 거치지 않고 같은 발송 함수로 보낸다."""

from io import StringIO

import pytest
from django.core import mail
from django.core.management import call_command

from applications.models import ContactNotice
from tests.factories import make_application, make_notice
from tests.notifications.conftest import TODAY

pytestmark = pytest.mark.django_db


def run() -> str:
    out = StringIO()
    call_command("send_contact_notices", stdout=out)
    return out.getvalue()


def test_command_sends_due_notices_without_queue(queued_tasks, staff):
    auto = make_notice(make_application(contact_date=TODAY, email="auto@example.com"))
    manual = make_notice(
        make_application(email="manual@example.com"), kind="manual", requested_by=staff
    )
    later = make_notice(make_application())

    run()

    assert queued_tasks == []
    assert [message.to for message in mail.outbox] == [["auto@example.com"], ["manual@example.com"]]
    statuses = dict(ContactNotice.objects.values_list("pk", "status"))
    assert statuses == {auto.pk: "sent", manual.pk: "sent", later.pk: "pending"}


def test_command_twice_sends_each_mail_once():
    make_notice(make_application(contact_date=TODAY))
    make_notice(make_application(contact_date=TODAY))

    first = run()
    second = run()

    assert len(mail.outbox) == 2
    assert first.strip() == "안내 발송: 보냄 2, 재시도 0, 실패 0, 취소 0, 건너뜀 0, 기록 실패 0"
    assert second.strip() == "안내 발송: 보냄 0, 재시도 0, 실패 0, 취소 0, 건너뜀 0, 기록 실패 0"


def test_command_output_has_counts_only(failing_mail, staff):
    private = ["김비밀", "secret@example.com", "서울시 비밀로 1"]
    make_notice(
        make_application(contact_date=TODAY, name=private[0], email=private[1], address=private[2])
    )
    make_notice(make_application(), kind="manual", requested_by=staff)
    make_notice(make_application(contact_date=TODAY, status="completed"))

    output = run()

    assert output.strip() == "안내 발송: 보냄 0, 재시도 1, 실패 1, 취소 1, 건너뜀 0, 기록 실패 0"
    for value in private:
        assert value not in output


def test_command_counts_sent_but_unrecorded(monkeypatch):
    make_notice(make_application(contact_date=TODAY))

    def broken(self, now=None):
        raise RuntimeError("저장 실패")

    monkeypatch.setattr(ContactNotice, "record_success", broken)

    assert run().strip() == "안내 발송: 보냄 0, 재시도 0, 실패 0, 취소 0, 건너뜀 0, 기록 실패 1"

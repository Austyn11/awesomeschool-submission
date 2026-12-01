"""정기 작업과 발송 작업(docs/spec.md 8절 "발송", 9절)."""

from datetime import timedelta

import pytest
from django.core import mail
from kombu.exceptions import OperationalError

from applications import tasks
from applications.models import ContactNotice
from tests.factories import kst, make_application, make_notice
from tests.notifications.conftest import TODAY

pytestmark = pytest.mark.django_db

YESTERDAY = TODAY - timedelta(days=1)
TOMORROW = TODAY + timedelta(days=1)
SEND = "applications.send_contact_notice"


def auto_notice(contact_date=TODAY, **fields) -> ContactNotice:
    return make_notice(make_application(contact_date=contact_date), **fields)


def queued_ids(queued_tasks) -> list[int]:
    assert {name for name, _, _ in queued_tasks} <= {SEND}
    return [args[0] for _, args, _ in queued_tasks]


def test_mail05_dispatch_queues_today_auto_only_after_send_hour(frozen_now, queued_tasks):
    today = auto_notice()
    auto_notice(TOMORROW)

    frozen_now.move_to(kst(2026, 3, 10, 7, 59))
    assert tasks.dispatch_contact_notices() == {"queued": 0}
    assert queued_tasks == []

    frozen_now.move_to(kst(2026, 3, 10, 8, 0))
    assert tasks.dispatch_contact_notices() == {"queued": 1}
    assert queued_ids(queued_tasks) == [today.pk]


def test_mail05_dispatch_queues_manual_at_any_time(frozen_now, queued_tasks, staff):
    manual = make_notice(make_application(contact_date=TOMORROW), kind="manual", requested_by=staff)

    frozen_now.move_to(kst(2026, 3, 10, 3, 0))

    assert tasks.dispatch_contact_notices() == {"queued": 1}
    assert queued_ids(queued_tasks) == [manual.pk]


def test_mail05_dispatch_skips_overdue_pending_and_leaves_status(queued_tasks):
    overdue = auto_notice(YESTERDAY)

    assert tasks.dispatch_contact_notices() == {"queued": 0}

    assert queued_tasks == []
    overdue.refresh_from_db()
    assert overdue.status == "pending"
    assert overdue.attempts == 0


def test_dispatch_queues_ids_only(queued_tasks, staff):
    first = auto_notice()
    second = make_notice(make_application(), kind="manual", requested_by=staff)
    auto_notice(status="sent")

    assert tasks.dispatch_contact_notices() == {"queued": 2}

    # 인자는 기록의 번호 하나다. 이름이나 주소가 큐에 실리지 않는다.
    assert queued_tasks == [(SEND, (first.pk,), {}), (SEND, (second.pk,), {})]


def test_dispatch_expires_queued_tasks_before_next_run(monkeypatch):
    auto_notice()
    options_seen = []

    def record(self, args=None, kwargs=None, **options):
        options_seen.append(options)

    monkeypatch.setattr("celery.app.task.Task.apply_async", record)

    tasks.dispatch_contact_notices()

    # 다음 실행(10분 뒤)이 다시 넣으므로 오래된 작업은 버린다. 예약 실행(eta)은 쓰지 않는다.
    assert options_seen == [{"expires": 600}]


def test_dispatch_twice_is_safe(queued_tasks):
    notice = auto_notice()

    tasks.dispatch_contact_notices()
    tasks.dispatch_contact_notices()
    assert queued_ids(queued_tasks) == [notice.pk, notice.pk]

    # 큐에 두 번 들어간 작업을 그대로 실행한다.
    results = [tasks.send_contact_notice(*args) for _, args, _ in queued_tasks]

    assert results == ["sent", "skipped"]
    assert len(mail.outbox) == 1


def test_dispatch_returns_count_and_error_name_when_queue_fails(monkeypatch, caplog):
    notices = [auto_notice(), auto_notice(), auto_notice()]
    calls = []

    def flaky(self, args=None, kwargs=None, **options):
        if calls:
            raise OperationalError("redis://secret-host:6379 연결 실패")
        calls.append(args)

    monkeypatch.setattr("celery.app.task.Task.apply_async", flaky)

    assert tasks.dispatch_contact_notices() == {"queued": 1, "error": "OperationalError"}

    assert "secret-host" not in caplog.text
    assert "OperationalError" in caplog.text
    # 기록은 대기로 남아 다음 실행이 다시 넣는다.
    assert {notice.status for notice in ContactNotice.objects.all()} == {"pending"}
    assert len(notices) == 3


def test_dispatch_returns_error_name_when_lookup_fails(monkeypatch):
    def broken(**kwargs):
        raise RuntimeError("조회 실패")

    monkeypatch.setattr("applications.selectors.contact_notices_due_for_sending", broken)

    assert tasks.dispatch_contact_notices() == {"queued": 0, "error": "RuntimeError"}


def test_send_task_returns_result_without_raising(failing_mail, staff):
    auto = auto_notice()
    manual = make_notice(make_application(), kind="manual", requested_by=staff)

    assert tasks.send_contact_notice(auto.pk) == "retry"
    assert tasks.send_contact_notice(manual.pk) == "failed"
    assert tasks.send_contact_notice(999_999) == "skipped"


def test_tasks_are_registered_by_name():
    assert tasks.dispatch_contact_notices.name == "applications.dispatch_contact_notices"
    assert tasks.send_contact_notice.name == SEND


def test_mail07_enqueue_stops_at_queue_failure_without_raising(staff, monkeypatch, caplog):
    calls = []

    def flaky(self, args=None, kwargs=None, **options):
        if calls:
            raise OperationalError("redis://secret-host:6379 연결 실패")
        calls.append((tuple(args), options))

    monkeypatch.setattr("celery.app.task.Task.apply_async", flaky)

    assert tasks.enqueue_contact_notices([11, 12, 13]) == 1

    # 오래된 작업은 버린다. 정기 실행이 넣는 작업과 같다.
    assert calls == [((11,), {"expires": 600})]
    assert "secret-host" not in caplog.text
    assert "OperationalError" in caplog.text


def test_mail07_queued_twice_by_request_and_dispatch_sends_one_mail(staff, queued_tasks):
    # 뷰가 바로 넣은 작업과 정기 실행이 넣은 작업이 같은 기록을 가리켜도 메일은 한 통이다.
    manual = make_notice(make_application(), kind="manual", requested_by=staff)

    tasks.enqueue_contact_notices([manual.pk])
    tasks.dispatch_contact_notices()

    results = [tasks.send_contact_notice(*args) for _, args, _ in queued_tasks]
    assert results == ["sent", "skipped"]
    assert len(mail.outbox) == 1

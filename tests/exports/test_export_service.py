import logging
import threading
import time
from datetime import timedelta

import pytest
from django.db import connection, connections
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from common.errors import NON_FIELD, Conflict, ValidationFailed
from exports import services
from exports.models import ExportJob
from exports.sheets import FakeSheetsClient, SheetsError, TemporarySheetsError
from tests.exports.conftest import SPREADSHEET_ID
from tests.factories import kst, make_application, make_course, make_user

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("sheets_settings")]


def no_sleep(seconds):
    raise AssertionError("기다릴 일이 없는 경우입니다.")


def run(staff, client, filters=None, **options):
    options.setdefault("sleep", no_sleep)
    return services.export_to_sheets(actor=staff, filters=filters or {}, client=client, **options)


def running_job(staff, started_ago=timedelta(0)):
    return ExportJob.objects.create(
        requested_by=staff,
        spreadsheet_id=SPREADSHEET_ID,
        status=ExportJob.Status.RUNNING,
        started_at=timezone.now() - started_ago,
    )


def test_export01_sheets_gets_all_filtered_rows_in_created_order(staff, frozen_today):
    course = make_course(slug="python")
    expected = []
    for minute in range(30):
        frozen_today.move_to(kst(2026, 3, 10, 12, minute))
        expected.append(str(make_application(course=course).pk))
    make_application(course=make_course(slug="other"))
    fake = FakeSheetsClient()

    job = run(staff, fake, {"course": "python", "ordering": "-created_at", "page": "2"})

    ((spreadsheet_id, title, rows),) = fake.calls
    assert (spreadsheet_id, title) == (SPREADSHEET_ID, "신청목록")
    assert rows[0] == list(services.COLUMNS)
    assert [row[0] for row in rows[1:]] == expected
    assert job.row_count == 30


def test_export02_sheets_rows_are_guarded(staff):
    make_application(name="=1+1")
    fake = FakeSheetsClient()

    run(staff, fake)

    assert fake.calls[0][2][1][2] == "'=1+1"


def test_export03_request_while_running_is_409_with_job_id(staff):
    existing = running_job(staff, started_ago=timedelta(seconds=10))
    fake = FakeSheetsClient()

    with pytest.raises(Conflict) as caught:
        run(staff, fake)

    assert caught.value.code == "export_in_progress"
    assert caught.value.extra == {"job_id": existing.pk}
    assert fake.calls == []
    assert ExportJob.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_export03_concurrent_requests_run_one_export(run_concurrently):
    staff = make_user()
    make_application()
    fake = FakeSheetsClient(on_call=lambda: time.sleep(0.5))

    results = run_concurrently(lambda: run(staff, fake), lambda: run(staff, fake))

    jobs = [result for result in results if isinstance(result, ExportJob)]
    conflicts = [result for result in results if isinstance(result, Conflict)]
    assert len(jobs) == 1, results
    assert len(conflicts) == 1, results
    assert jobs[0].status == ExportJob.Status.SUCCEEDED
    assert conflicts[0].code == "export_in_progress"
    assert conflicts[0].extra == {"job_id": jobs[0].pk}
    assert len(fake.calls) == 1
    assert ExportJob.objects.count() == 1


def test_export03_database_constraint_becomes_409(staff, monkeypatch):
    # 두 요청이 사전 조회를 함께 통과한 경우. 사전 조회가 아무것도 못 본 것으로 만든다.
    existing = running_job(staff)
    answers = iter([None, existing])
    monkeypatch.setattr(services, "_active_job", lambda spreadsheet_id: next(answers))
    fake = FakeSheetsClient()

    with pytest.raises(Conflict) as caught:
        run(staff, fake)

    assert caught.value.code == "export_in_progress"
    assert caught.value.extra == {"job_id": existing.pk}
    assert fake.calls == []
    # 제약에 걸린 뒤에도 같은 트랜잭션에서 조회할 수 있다(세이브포인트).
    assert ExportJob.objects.count() == 1


def test_export03_new_request_passes_after_previous_finished(staff):
    fake = FakeSheetsClient(errors=[SheetsError("not_shared")])
    first = run(staff, fake)
    assert first.status == ExportJob.Status.FAILED

    second = run(staff, fake)
    third = run(staff, fake)

    assert second.status == third.status == ExportJob.Status.SUCCEEDED
    assert len(fake.calls) == 3


def test_export03_stale_running_job_is_failed_by_next_request(staff, frozen_today):
    stuck = running_job(staff)
    fake = FakeSheetsClient()

    frozen_today.shift(timedelta(minutes=1))
    with pytest.raises(Conflict):
        run(staff, fake)
    stuck.refresh_from_db()
    assert stuck.status == ExportJob.Status.RUNNING

    frozen_today.shift(timedelta(minutes=2))
    job = run(staff, fake)

    stuck.refresh_from_db()
    assert stuck.status == ExportJob.Status.FAILED
    assert stuck.error_kind == "stale"
    assert stuck.finished_at == timezone.now()
    assert job.status == ExportJob.Status.SUCCEEDED
    assert len(fake.calls) == 1


def test_export03_late_finish_does_not_revive_job_marked_stale(staff):
    # 멈춘 줄 알았던 실행이 뒤늦게 끝나도, 다음 요청이 실패로 바꾼 기록을 되돌리지 않는다.
    def mark_stale():
        ExportJob.objects.update(status=ExportJob.Status.FAILED, error_kind="stale")

    job = run(staff, FakeSheetsClient(on_call=mark_stale))

    assert job.status == ExportJob.Status.FAILED
    assert job.error_kind == "stale"
    assert job.result_url == ""


def test_export04_over_limit_is_rejected_without_job_or_call(staff, settings):
    settings.SHEETS_EXPORT_MAX_ROWS = 3
    for _ in range(4):
        make_application()
    fake = FakeSheetsClient()

    with pytest.raises(ValidationFailed) as caught:
        run(staff, fake)

    (message,) = caught.value.errors[NON_FIELD]
    assert "3행" in message
    assert "기간" in message
    assert "CSV" in message
    assert fake.calls == []
    assert not ExportJob.objects.exists()


def test_export04_exactly_limit_is_exported(staff, settings):
    settings.SHEETS_EXPORT_MAX_ROWS = 3
    for _ in range(3):
        make_application()

    job = run(staff, FakeSheetsClient())

    assert job.status == ExportJob.Status.SUCCEEDED
    assert job.row_count == 3


def test_export04_limit_is_checked_on_the_rows_that_are_written(staff, settings):
    # 행 수를 따로 세고 나서 다시 읽으면, 그 사이에 접수된 신청으로 한도를 넘겨 쓸 수 있다.
    # 신청을 한 번만 읽고, 읽은 그 행으로 한도를 본다.
    settings.SHEETS_EXPORT_MAX_ROWS = 3
    for _ in range(3):
        make_application()

    with CaptureQueriesContext(connection) as queries:
        run(staff, FakeSheetsClient())

    reads = [
        query["sql"]
        for query in queries
        if 'FROM "applications_application"' in query["sql"] and query["sql"].startswith("SELECT")
    ]
    assert len(reads) == 1
    assert "COUNT(" not in reads[0]


@pytest.mark.parametrize(
    ("spreadsheet_id", "key_file"), [("", ""), ("sheet", ""), ("", "/key.json")]
)
def test_export05_without_settings_is_409_without_job(staff, settings, spreadsheet_id, key_file):
    settings.GOOGLE_SHEETS_SPREADSHEET_ID = spreadsheet_id
    settings.GOOGLE_SERVICE_ACCOUNT_FILE = key_file
    fake = FakeSheetsClient()

    assert services.sheets_configured() is False
    with pytest.raises(Conflict) as caught:
        run(staff, fake)

    assert caught.value.code == "sheets_not_configured"
    assert fake.calls == []
    assert not ExportJob.objects.exists()


def test_export_stores_only_allowed_filter_keys(staff):
    filters = {
        "course": "python",
        "status": "received",
        "contact_date_from": "2026-03-01",
        "contact_date_to": "",
        "q": "홍길동",
        "mail": "missed",
        "ordering": "contact_date",
    }

    job = run(staff, FakeSheetsClient(), filters)

    job.refresh_from_db()
    assert job.filters == {
        "course": "python",
        "status": "received",
        "contact_date_from": "2026-03-01",
    }
    assert job.requested_by == staff
    assert job.spreadsheet_id == SPREADSHEET_ID


def test_export_ignores_search_and_mail_filters(staff):
    make_application(name="홍길동")
    make_application(name="김철수")
    fake = FakeSheetsClient()

    job = run(staff, fake, {"q": "홍길동", "mail": "failed"})

    assert job.row_count == 2


@pytest.mark.parametrize(
    ("key", "value"), [("status", "x"), ("contact_date_from", "어제"), ("contact_date_to", "3/1")]
)
def test_export_with_bad_filter_is_400(staff, key, value):
    fake = FakeSheetsClient()

    with pytest.raises(ValidationFailed) as caught:
        run(staff, fake, {key: value})

    assert list(caught.value.errors) == [key]
    assert fake.calls == []
    assert not ExportJob.objects.exists()


def test_export_marks_success_with_row_count_and_url(staff):
    make_application()
    make_application()

    job = run(staff, FakeSheetsClient())

    job.refresh_from_db()
    assert job.status == ExportJob.Status.SUCCEEDED
    assert job.row_count == 2
    assert job.result_url == FakeSheetsClient.url
    assert job.error_kind == ""
    assert job.started_at == job.finished_at == timezone.now()


def test_export_uses_configured_client_by_default(staff, fake_sheets):
    job = services.export_to_sheets(actor=staff, filters={})

    assert job.status == ExportJob.Status.SUCCEEDED
    assert len(fake_sheets.calls) == 1


def test_export_retries_temporary_error_once(staff):
    make_application()
    waits = []
    fake = FakeSheetsClient(errors=[TemporarySheetsError("temporary")])

    job = run(staff, fake, sleep=waits.append)

    assert job.status == ExportJob.Status.SUCCEEDED
    assert len(fake.calls) == 2
    assert fake.calls[0] == fake.calls[1]
    assert waits == [1]


def test_export_gives_up_after_second_temporary_error(staff):
    waits = []
    fake = FakeSheetsClient(errors=[TemporarySheetsError("temporary")] * 3)

    job = run(staff, fake, sleep=waits.append)

    assert job.status == ExportJob.Status.FAILED
    assert job.error_kind == "temporary"
    assert len(fake.calls) == 2
    assert waits == [1]


@pytest.mark.parametrize("kind", ["not_shared", "not_found", "RefreshError"])
def test_export_does_not_retry_permanent_errors(staff, kind):
    fake = FakeSheetsClient(errors=[SheetsError(kind)])

    job = run(staff, fake)

    assert job.status == ExportJob.Status.FAILED
    assert job.error_kind == kind
    assert len(fake.calls) == 1


def test_export_failure_stores_error_kind_only(staff, caplog):
    make_application(name="홍길동", email="hong@example.com", address="서울시 중구 1번지")

    class Leaky(SheetsError):
        def __str__(self):
            return "홍길동 hong@example.com 서울시 중구 1번지"

    fake = FakeSheetsClient(errors=[Leaky("not_shared")])

    with caplog.at_level(logging.DEBUG):
        job = run(staff, fake)

    job.refresh_from_db()
    assert job.status == ExportJob.Status.FAILED
    assert job.error_kind == "not_shared"
    assert job.result_url == ""
    assert job.row_count is None
    assert job.finished_at is not None
    stored = " ".join(str(value) for value in ExportJob.objects.values().get().values())
    for private in ("홍길동", "hong@example.com", "서울시 중구"):
        assert private not in stored
        assert private not in caplog.text
    assert f"job={job.pk}" in caplog.text
    assert "not_shared" in caplog.text


def test_export_success_log_has_no_personal_data(staff, caplog):
    make_application(name="홍길동", email="hong@example.com", address="서울시 중구 1번지")

    with caplog.at_level(logging.DEBUG):
        job = run(staff, FakeSheetsClient())

    assert f"job={job.pk}" in caplog.text
    assert "rows=1" in caplog.text
    for private in ("홍길동", "hong@example.com", "서울시 중구"):
        assert private not in caplog.text


def test_export_unexpected_error_does_not_leave_job_running(staff, caplog):
    make_application(name="홍길동")
    fake = FakeSheetsClient(errors=[RuntimeError("홍길동의 행에서 오류")])

    with caplog.at_level(logging.DEBUG):
        job = run(staff, fake)

    job.refresh_from_db()
    assert job.status == ExportJob.Status.FAILED
    assert job.error_kind == "RuntimeError"
    assert job.finished_at is not None
    assert "홍길동" not in caplog.text
    # 다음 요청을 막지 않는다.
    assert run(staff, FakeSheetsClient()).status == ExportJob.Status.SUCCEEDED


@pytest.mark.django_db(transaction=True)
def test_export_does_not_hold_transaction_during_call():
    staff = make_user()
    seen = {}

    def during_call():
        seen["in_transaction"] = connection.in_atomic_block

        def read_from_other_connection():
            seen["statuses"] = list(ExportJob.objects.values_list("status", flat=True))
            connections.close_all()

        thread = threading.Thread(target=read_from_other_connection)
        thread.start()
        thread.join(timeout=10)

    job = run(staff, FakeSheetsClient(on_call=during_call))

    assert seen == {"in_transaction": False, "statuses": ["running"]}
    assert job.status == ExportJob.Status.SUCCEEDED


def test_failure_message_tells_what_staff_can_do():
    not_shared = services.failure_message("not_shared")
    not_found = services.failure_message("not_found")
    retry = "잠시 뒤 다시 시도해 주세요"

    assert "공유" in not_shared
    assert "스프레드시트 ID" in not_found
    assert retry not in not_shared
    assert retry not in not_found
    for kind in ("temporary", "stale", "RuntimeError", "anything"):
        assert retry in services.failure_message(kind)
    assert services.failure_message("") == ""


def test_get_export_job_returns_job_or_raises(staff):
    job = run(staff, FakeSheetsClient())

    assert services.get_export_job(job.pk) == job
    with pytest.raises(ExportJob.DoesNotExist):
        services.get_export_job(job.pk + 1)


class Clock:
    """테스트가 움직이는 단조 시계."""

    def __init__(self):
        self.now = 500.0

    def __call__(self):
        return self.now

    def spend(self, seconds):
        def advance():
            self.now += seconds

        return advance


def test_export_gives_client_one_deadline_of_25_seconds(staff):
    clock = Clock()
    fake = FakeSheetsClient()

    run(staff, fake, clock=clock)

    (deadline,) = fake.deadlines
    assert deadline.remaining() == 25


def test_export_does_not_retry_when_first_attempt_used_the_time(staff):
    clock = Clock()
    fake = FakeSheetsClient(errors=[TemporarySheetsError("temporary")], on_call=clock.spend(16))

    # 남은 9초로는 쉬고 다시 쓸 수 없다. 기다리지도, 다시 부르지도 않는다.
    job = run(staff, fake, clock=clock)

    assert job.status == ExportJob.Status.FAILED
    assert job.error_kind == "temporary"
    assert len(fake.calls) == 1


def test_export_retries_with_same_deadline_when_time_is_left(staff):
    clock = Clock()
    waits = []
    fake = FakeSheetsClient(errors=[TemporarySheetsError("temporary")], on_call=clock.spend(7))

    job = run(staff, fake, clock=clock, sleep=waits.append)

    assert job.status == ExportJob.Status.SUCCEEDED
    assert waits == [1]
    first, second = fake.deadlines
    # 두 번째 시도는 새 25초를 받지 않는다. 같은 마감의 남은 시간을 쓴다.
    assert first is second
    assert first.remaining() == 25 - 14


def test_export_timeout_is_recorded_as_timeout(staff):
    clock = Clock()
    fake = FakeSheetsClient(errors=[TemporarySheetsError("timeout")], on_call=clock.spend(25))

    job = run(staff, fake, clock=clock)

    assert job.status == ExportJob.Status.FAILED
    assert job.error_kind == "timeout"
    assert len(fake.calls) == 1


def test_export_keeps_timeout_kind_when_retry_also_fails(staff):
    clock = Clock()
    fake = FakeSheetsClient(
        errors=[TemporarySheetsError("timeout"), TemporarySheetsError("temporary")],
        on_call=clock.spend(6),
    )

    # 첫 시도에서 끊긴 쓰기가 적용됐을 수 있다. 뒤의 실패가 그 사실을 덮지 않는다.
    job = run(staff, fake, clock=clock, sleep=lambda seconds: None)

    assert len(fake.calls) == 2
    assert job.error_kind == "timeout"


def test_failure_message_for_timeout_warns_sheet_may_have_changed():
    message = services.failure_message("timeout")

    assert "바뀌었을 수 있" in message
    assert "확인" in message

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from exports.models import ExportJob

pytestmark = pytest.mark.django_db


def make_job(staff, status="running", spreadsheet_id="sheet-1", **fields):
    return ExportJob.objects.create(
        requested_by=staff, status=status, spreadsheet_id=spreadsheet_id, **fields
    )


def test_export03_second_active_job_for_same_sheet_is_rejected_by_database(staff):
    make_job(staff, status="running")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_job(staff, status="running")


def test_export03_finished_jobs_do_not_block_new_job(staff):
    make_job(staff, status="succeeded")
    make_job(staff, status="failed")
    assert make_job(staff, status="running").pk


def test_export03_other_sheet_can_run_at_same_time(staff):
    make_job(staff, spreadsheet_id="sheet-1")
    assert make_job(staff, spreadsheet_id="sheet-2").pk


def test_export03_finishing_job_frees_the_sheet(staff):
    job = make_job(staff, status="running")
    job.status = ExportJob.Status.FAILED
    job.save()
    assert make_job(staff).pk


def test_export_job_defaults(staff):
    job = make_job(staff)
    # 내보내기는 요청 안에서 바로 실행한다. 큐에서 기다리는 상태가 없다.
    assert job.status == ExportJob.Status.RUNNING == "running"
    assert ExportJob.Status.values == ["running", "succeeded", "failed"]
    assert job.filters == {}
    assert (job.row_count, job.result_url, job.error_kind) == (None, "", "")
    assert (job.started_at, job.finished_at) == (None, None)
    assert ExportJob.ACTIVE_STATUSES == ("running",)


def test_export_job_rejects_filter_keys_outside_allow_list(staff):
    allowed = {
        "course": "ai",
        "status": "received",
        "contact_date_from": "2026-03-01",
        "contact_date_to": "2026-03-31",
    }
    assert make_job(staff, filters=allowed).filters == allowed

    with pytest.raises(ValueError):
        make_job(staff, spreadsheet_id="sheet-2", filters={"q": "kim"})
    assert ExportJob.objects.count() == 1


def test_requester_of_export_job_cannot_be_deleted(staff):
    make_job(staff)
    with pytest.raises(ProtectedError):
        staff.delete()

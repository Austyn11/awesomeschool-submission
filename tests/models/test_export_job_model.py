import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from exports.models import ExportJob

pytestmark = pytest.mark.django_db


def make_job(staff, status="queued", spreadsheet_id="sheet-1", **fields):
    return ExportJob.objects.create(
        requested_by=staff, status=status, spreadsheet_id=spreadsheet_id, **fields
    )


@pytest.mark.parametrize(
    ("first", "second"),
    [("queued", "queued"), ("queued", "running"), ("running", "queued"), ("running", "running")],
)
def test_export03_second_active_job_for_same_sheet_is_rejected_by_database(staff, first, second):
    make_job(staff, status=first)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_job(staff, status=second)


def test_export03_finished_jobs_do_not_block_new_job(staff):
    make_job(staff, status="succeeded")
    make_job(staff, status="failed")
    assert make_job(staff, status="queued").pk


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
    assert job.status == ExportJob.Status.QUEUED == "queued"
    assert job.filters == {}
    assert (job.row_count, job.result_url, job.error_kind) == (None, "", "")
    assert (job.started_at, job.finished_at) == (None, None)
    assert ExportJob.ACTIVE_STATUSES == ("queued", "running")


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

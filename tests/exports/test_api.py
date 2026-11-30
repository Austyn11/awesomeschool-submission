import pytest
from django.test import Client
from django.utils import timezone

from exports.models import ExportJob
from exports.sheets import SheetsError, TemporarySheetsError
from tests.exports.conftest import SPREADSHEET_ID
from tests.factories import make_application, make_course

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("sheets_settings")]

URL = "/api/v1/exports/"


def post(client, body=None):
    return client.post(URL, body or {}, content_type="application/json")


def test_export_create_returns_201_with_result_url(staff_client, staff, fake_sheets):
    course = make_course(slug="python")
    make_application(course=course)
    make_application(course=course)
    make_application()

    response = post(staff_client, {"course": "python", "contact_date_from": "2026-03-01"})

    assert response.status_code == 201
    job = ExportJob.objects.get()
    assert response.json() == {
        "id": job.pk,
        "status": "succeeded",
        "status_label": "완료",
        "row_count": 2,
        "result_url": fake_sheets.url,
        "error_kind": "",
        "message": "",
        "created_at": "2026-03-10T12:00:00+09:00",
        "finished_at": "2026-03-10T12:00:00+09:00",
    }
    assert job.requested_by == staff
    assert job.filters == {"course": "python", "contact_date_from": "2026-03-01"}
    assert len(fake_sheets.calls[0][2]) == 3


def test_export_create_returns_201_with_failed_status_and_message(staff_client, fake_sheets):
    fake_sheets.errors = [SheetsError("not_shared")]

    response = post(staff_client)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["status_label"] == "실패"
    assert body["error_kind"] == "not_shared"
    assert "공유" in body["message"]
    assert body["result_url"] == ""
    assert body["row_count"] is None


def test_export03_create_while_running_is_409_with_job_id(staff_client, staff, fake_sheets):
    running = ExportJob.objects.create(
        requested_by=staff,
        spreadsheet_id=SPREADSHEET_ID,
        status=ExportJob.Status.RUNNING,
        started_at=timezone.now(),
    )

    response = post(staff_client)

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "export_in_progress"
    assert body["job_id"] == running.pk
    assert body["message"]
    assert fake_sheets.calls == []


def test_export04_create_over_limit_is_400_with_guidance(staff_client, settings, fake_sheets):
    settings.SHEETS_EXPORT_MAX_ROWS = 1
    make_application()
    make_application()

    response = post(staff_client)

    assert response.status_code == 400
    (message,) = response.json()["errors"]["non_field_errors"]
    assert "기간" in message
    assert "CSV" in message
    assert fake_sheets.calls == []
    assert not ExportJob.objects.exists()


def test_export05_create_without_settings_is_409(staff_client, no_sheets_settings, fake_sheets):
    response = post(staff_client)

    assert response.status_code == 409
    assert response.json()["code"] == "sheets_not_configured"
    assert response.json()["message"]
    assert fake_sheets.calls == []


def test_export05_csv_works_without_settings(staff_client, no_sheets_settings):
    make_application()

    response = staff_client.get("/api/v1/manage/applications/export.csv")

    assert response.status_code == 200
    assert len(b"".join(response.streaming_content).splitlines()) == 2


def test_export_create_does_not_use_queue(staff_client, fake_sheets, queued_tasks):
    response = post(staff_client)

    assert response.status_code == 201
    assert response.json()["status"] == "succeeded"
    assert queued_tasks == []


def test_export_create_with_bad_filter_is_400_on_that_field(staff_client, fake_sheets):
    response = post(staff_client, {"status": "x", "contact_date_to": "내일"})

    assert response.status_code == 400
    assert sorted(response.json()["errors"]) == ["contact_date_to", "status"]
    assert not ExportJob.objects.exists()


def test_export_create_with_non_object_body_is_400(staff_client, fake_sheets):
    response = staff_client.post(URL, "[1]", content_type="application/json")

    assert response.status_code == 400
    assert "errors" in response.json()
    assert fake_sheets.calls == []


def test_export_create_ignores_search_and_other_names(staff_client, fake_sheets):
    make_application(name="홍길동")
    make_application(name="김철수")

    response = post(staff_client, {"q": "홍길동", "mail": "failed", "ordering": "x", "page": 3})

    assert response.status_code == 201
    assert response.json()["row_count"] == 2
    assert ExportJob.objects.get().filters == {}


def test_export_detail_reports_status_and_failure_message(staff_client, fake_sheets):
    fake_sheets.errors = [SheetsError("temporary"), None]
    failed_id = post(staff_client).json()["id"]
    succeeded_id = post(staff_client).json()["id"]

    failed = staff_client.get(f"{URL}{failed_id}/")
    succeeded = staff_client.get(f"{URL}{succeeded_id}/")

    assert failed.status_code == succeeded.status_code == 200
    assert failed.json()["status"] == "failed"
    assert failed.json()["error_kind"] == "temporary"
    assert "잠시 뒤 다시 시도해 주세요" in failed.json()["message"]
    assert succeeded.json()["status"] == "succeeded"
    assert succeeded.json()["message"] == ""
    assert succeeded.json()["result_url"] == fake_sheets.url


def test_export_detail_of_missing_job_is_404(staff_client):
    response = staff_client.get(f"{URL}999/")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_export_api_requires_staff(client, fake_sheets):
    created = post(client)
    detail = client.get(f"{URL}1/")

    assert created.status_code == detail.status_code == 403
    assert created.json()["code"] == detail.json()["code"] == "forbidden"
    assert fake_sheets.calls == []
    assert not ExportJob.objects.exists()


def test_export_api_does_not_accept_spreadsheet_id(staff_client, fake_sheets):
    response = post(staff_client, {"spreadsheet_id": "someone-elses-sheet"})

    assert response.status_code == 201
    assert fake_sheets.calls[0][0] == SPREADSHEET_ID
    assert ExportJob.objects.get().spreadsheet_id == SPREADSHEET_ID


def test_export_api_is_not_wrapped_in_transaction(settings):
    # 요청 전체를 트랜잭션으로 묶으면 실행중 기록이 Google 호출 뒤에야 커밋된다.
    assert settings.DATABASES["default"].get("ATOMIC_REQUESTS", False) is False


def test_export_create_with_nul_in_course_is_400(staff_client, fake_sheets):
    response = post(staff_client, {"course": "py\x00thon"})

    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["course"]
    assert fake_sheets.calls == []
    assert not ExportJob.objects.exists()


def test_export_create_timeout_message_warns_sheet_may_have_changed(staff_client, fake_sheets):
    fake_sheets.errors = [TemporarySheetsError("timeout"), TemporarySheetsError("timeout")]

    response = post(staff_client)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["error_kind"] == "timeout"
    assert "바뀌었을 수 있" in body["message"]


def test_export_create_without_csrf_token_is_403_and_runs_nothing(staff, fake_sheets):
    client = Client(enforce_csrf_checks=True)
    client.force_login(staff)

    response = post(client)

    # 로그인한 요청의 CSRF는 DRF의 세션 인증이 확인한다. 응답의 코드는 공통 처리기가 정한다.
    assert response.status_code == 403
    assert set(response.json()) == {"code", "message"}
    assert fake_sheets.calls == []
    assert not ExportJob.objects.exists()

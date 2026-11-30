import pytest

from common.api import exception_handler

pytestmark = pytest.mark.urls("tests.common.urls")


def test_validation_failed_becomes_400_with_field_errors(client):
    response = client.get("/validation-failed/")
    assert response.status_code == 400
    assert response.json() == {"errors": {"email": ["x"]}}


def test_serializer_error_has_same_shape_as_validation_failed(client):
    response = client.get("/serializer/", {"email": "not-an-email"})
    assert response.status_code == 400
    body = response.json()
    assert list(body) == ["errors"]
    assert list(body["errors"]) == ["email"]
    assert isinstance(body["errors"]["email"][0], str)


def test_list_validation_error_goes_under_non_field_errors(client):
    response = client.get("/list-error/")
    assert response.status_code == 400
    assert response.json() == {"errors": {"non_field_errors": ["x"]}}


def test_conflict_becomes_409_with_code_message_and_extra(client):
    response = client.get("/conflict/")
    assert response.status_code == 409
    assert response.json() == {"code": "export_in_progress", "message": "m", "job_id": 7}


def test_model_does_not_exist_becomes_404(client):
    response = client.get("/missing/")
    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "요청한 데이터를 찾을 수 없습니다."}


def test_anonymous_request_to_protected_view_is_403(client):
    response = client.get("/protected/")
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert response.json()["message"]


def test_throttled_becomes_429(client):
    response = client.get("/throttled/")
    assert response.status_code == 429
    assert response.json()["code"] == "throttled"
    assert response["Retry-After"] == "30"


def test_other_api_errors_keep_their_status_with_code_and_message(client):
    response = client.get("/not-allowed/")
    assert response.status_code == 405
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "method_not_allowed"


def test_malformed_body_is_400_with_same_shape_as_other_400s(client):
    response = client.get("/parse-error/")
    assert response.status_code == 400
    body = response.json()
    assert list(body) == ["errors"]
    assert list(body["errors"]) == ["non_field_errors"]


def test_unknown_exception_is_not_swallowed():
    assert exception_handler(RuntimeError("boom"), {}) is None


def test_csrf_failure_on_api_has_same_shape_as_other_403():
    from django.test import Client

    response = Client(enforce_csrf_checks=True).post("/api/csrf-protected/", {})
    assert response.status_code == 403
    assert response["Content-Type"].startswith("application/json")
    assert set(response.json()) == {"code", "message"}
    # 권한 없음과 뜻이 다르다. 비회원인 신청자도 보는 응답이라 코드와 문구를 따로 둔다.
    assert response.json()["code"] == "csrf_failed"
    assert "담당자" not in response.json()["message"]
    assert "새로 고" in response.json()["message"]


def test_csrf_failure_on_page_stays_html():
    from django.test import Client

    response = Client(enforce_csrf_checks=True).post("/csrf-protected-page/", {})
    assert response.status_code == 403
    assert response["Content-Type"].startswith("text/html")


def test_csrf_protected_api_passes_with_token():
    from django.middleware.csrf import get_token
    from django.test import Client, RequestFactory

    client = Client(enforce_csrf_checks=True)
    request = RequestFactory().get("/")
    token = get_token(request)
    client.cookies["csrftoken"] = request.META["CSRF_COOKIE"]
    response = client.post("/api/csrf-protected/", {}, headers={"X-CSRFToken": token})
    assert response.status_code == 201


@pytest.mark.django_db
def test_csrf_failure_of_logged_in_request_has_same_code(staff):
    from django.test import Client

    # 로그인한 요청의 CSRF는 DRF의 세션 인증이 검사한다. CSRF_FAILURE_VIEW를 지나지 않는다.
    client = Client(enforce_csrf_checks=True)
    client.force_login(staff)
    response = client.post("/api/staff-write/", {})

    assert response.status_code == 403
    assert response.json()["code"] == "csrf_failed"
    assert "새로 고" in response.json()["message"]


@pytest.mark.django_db
def test_logged_out_request_to_staff_api_stays_forbidden():
    from django.test import Client

    response = Client(enforce_csrf_checks=True).post("/api/staff-write/", {})

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"

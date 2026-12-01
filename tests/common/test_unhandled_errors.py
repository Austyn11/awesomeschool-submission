"""잡히지 않은 오류의 응답과 로그(docs/spec.md 5절 "개인정보", 7절 "오류 응답")."""

import io
import logging
import logging.config

import pytest
from django.conf import settings
from django.test import Client

pytestmark = pytest.mark.urls("tests.common.urls")

PRIVATE = ["김비밀", "SECRET@example.com", "secret@example.com", "서울시 비밀로 1"]


@pytest.fixture
def server_log():
    """설정의 콘솔 핸들러와 같은 형식, 같은 필터로 적은 로그의 글자."""
    stream = io.StringIO()
    console = logging.getLogger().handlers
    configured = [h for h in console if getattr(h, "name", "") == "console"]
    assert configured, "설정의 console 핸들러가 루트 로거에 있어야 한다"
    handler = logging.StreamHandler(stream)
    handler.setFormatter(configured[0].formatter)
    for log_filter in configured[0].filters:
        handler.addFilter(log_filter)
    logger = logging.getLogger("django.request")
    logger.addHandler(handler)
    yield stream
    logger.removeHandler(handler)


@pytest.fixture
def crashing_client():
    return Client(raise_request_exception=False)


@pytest.mark.django_db
def test_data02_unhandled_database_error_log_has_no_row_values(crashing_client, server_log):
    response = crashing_client.get("/api/database-error/")

    assert response.status_code == 500
    text = server_log.getvalue()
    for private in PRIVATE:
        assert private not in text
    assert "Failing row" not in text
    # 원인을 찾을 것은 남는다: 예외의 이름, 제약의 이름, 발생한 위치.
    assert "IntegrityError" in text
    assert "applications_application_email_lowercase" in text
    assert "tests/common/urls.py" in text


def test_data02_unhandled_error_log_has_exception_name_without_message(crashing_client, server_log):
    crashing_client.get("/api/crash/")

    text = server_log.getvalue()
    assert "RuntimeError" in text
    assert "secret@example.com" not in text
    assert "처리하지 못했다" not in text


def test_unhandled_api_error_is_500_with_code_and_request_id(crashing_client, server_log):
    response = crashing_client.get("/api/crash/")

    assert response.status_code == 500
    body = response.json()
    request_id = response.headers["X-Request-ID"]
    assert body["code"] == "server_error"
    assert body["request_id"] == request_id
    assert request_id in body["message"]
    assert "secret@example.com" not in response.content.decode()
    # 같은 번호로 로그를 찾을 수 있다.
    assert request_id in server_log.getvalue()


def test_unhandled_page_error_is_korean_500_page_with_request_id(crashing_client):
    response = crashing_client.get("/crash-page/")

    assert response.status_code == 500
    page = response.content.decode()
    assert "일시적인 오류" in page
    assert response.headers["X-Request-ID"] in page
    assert "secret@example.com" not in page


def test_every_response_has_request_id_and_ids_differ(client):
    first = client.get("/validation-failed/").headers["X-Request-ID"]
    second = client.get("/validation-failed/").headers["X-Request-ID"]

    assert first and second and first != second


def test_request_id_from_client_is_not_trusted(client):
    response = client.get("/validation-failed/", headers={"X-Request-ID": "김비밀"})

    assert response.headers["X-Request-ID"] != "김비밀"


def test_console_handler_uses_the_safe_formatter():
    formatter = settings.LOGGING["handlers"]["console"]["formatter"]
    assert settings.LOGGING["formatters"][formatter]["()"] == "common.logs.SafeFormatter"

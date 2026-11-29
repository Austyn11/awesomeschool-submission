"""공개 접수 API. docs/spec.md 5절 "기본"과 "자동 제출 줄이기", 7절."""

import json
from datetime import date

import pytest
from django.test import Client

from applications.models import Application, ContactNotice
from tests.factories import make_application, make_course

pytestmark = pytest.mark.django_db

URL = "/api/v1/applications/"


def payload(**overrides):
    # 오늘은 2026-03-10이다.
    body = {
        "course": "open",
        "name": "홍길동",
        "email": "hong@example.com",
        "address": "서울시 종로구 1",
        "contact_date": "2026-03-12",
        "consented": True,
    }
    body.update(overrides)
    return body


def post(client, **overrides):
    return client.post(URL, data=json.dumps(payload(**overrides)), content_type="application/json")


@pytest.fixture
def course():
    return make_course(slug="open", title="공개 교육")


def test_app01_duplicate_email_is_400_on_email_field(client, course):
    make_application(course=course, email="hong@example.com")

    # 대소문자만 다른 이메일도 같은 이메일이다.
    response = post(client, email="Hong@Example.com")

    assert response.status_code == 400
    assert response.json() == {"errors": {"email": ["이미 이 교육에 신청한 이메일입니다."]}}
    assert Application.objects.count() == 1


@pytest.mark.parametrize("contact_date", ["2026-03-10", "2026-03-09"])
def test_app02_today_or_past_contact_date_is_400(client, course, contact_date):
    response = post(client, contact_date=contact_date)

    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["contact_date"]
    assert not Application.objects.exists()


def test_app03_unpublished_course_is_400_on_course_field(client):
    make_course(slug="hidden", is_published=False)

    hidden = post(client, course="hidden")
    missing = post(client, course="no-such-course")

    assert hidden.status_code == 400
    assert list(hidden.json()["errors"]) == ["course"]
    assert missing.json() == hidden.json()
    assert not Application.objects.exists()


def test_app03_closed_course_is_400_as_non_field_error(client):
    make_course(slug="closed", application_deadline=date(2026, 3, 9))

    response = post(client, course="closed")

    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["non_field_errors"]
    assert not Application.objects.exists()


def test_app06_requests_over_limit_get_429(client, course, settings):
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {"application_create": "2/hour"},
    }

    # 실패한 요청도 센다.
    first = post(client, email="a@example.com")
    second = post(client, email="not-an-email")
    third = post(client, email="c@example.com")

    assert [first.status_code, second.status_code, third.status_code] == [201, 400, 429]
    assert third.json()["code"] == "throttled"
    assert third.json()["message"]
    assert int(third["Retry-After"]) > 0
    # 한도를 넘은 요청은 접수하지 않는다.
    assert Application.objects.count() == 1


def test_application_create_returns_201_without_personal_data(client, course):
    response = post(client)

    assert response.status_code == 201
    # 신청 번호와 개인정보를 되돌려 주지 않는다(A1).
    assert response.json() == {"course": "open", "contact_date": "2026-03-12"}


def test_application_create_reserves_notice(client, course):
    post(client, email="Hong@Example.com")

    application = Application.objects.get()
    assert application.course == course
    assert application.email == "hong@example.com"
    assert application.status == Application.Status.RECEIVED
    assert application.consented_at is not None
    notice = ContactNotice.objects.get()
    assert notice.application == application
    assert notice.kind == ContactNotice.Kind.AUTO
    assert notice.status == ContactNotice.Status.PENDING
    assert notice.target_date == date(2026, 3, 12)


def test_application_create_reports_format_errors_by_field(client, course):
    body = payload(name="", email="not-an-email", address="가" * 256)
    del body["consented"]

    response = client.post(URL, data=json.dumps(body), content_type="application/json")

    assert response.status_code == 400
    errors = response.json()["errors"]
    assert set(errors) == {"name", "email", "address", "consented"}
    # 신청자가 화면에서 읽는 문구다.
    assert errors == {
        "name": ["이름을 입력해 주세요."],
        "email": ["이메일 주소의 형식을 확인해 주세요."],
        "address": ["주소는 255자까지 쓸 수 있습니다."],
        "consented": ["개인정보 수집·이용에 동의해 주세요."],
    }
    assert not Application.objects.exists()


def test_application_create_without_consent_is_400_on_consented_field(client, course):
    response = post(client, consented=False)

    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["consented"]
    assert not Application.objects.exists()


def test_application_create_without_csrf_token_is_403(course):
    client = Client(enforce_csrf_checks=True)

    response = post(client)

    assert response.status_code == 403
    assert set(response.json()) == {"code", "message"}
    assert response.json()["code"] == "forbidden"
    assert not Application.objects.exists()


def test_application_create_with_csrf_token_passes(course):
    client = Client(enforce_csrf_checks=True)
    # 화면을 열면 CSRF 쿠키가 내려온다. api.js가 그 값을 머리말에 붙인다.
    client.get("/courses/open/")
    token = client.cookies["csrftoken"].value

    response = client.post(
        URL,
        data=json.dumps(payload()),
        content_type="application/json",
        headers={"X-CSRFToken": token},
    )

    assert response.status_code == 201

"""공개 접수 API. docs/spec.md 5절 "기본"과 "자동 제출 줄이기", 7절."""

import json
from datetime import date

import pytest
from django.test import Client

from applications.models import Application, ContactNotice
from tests.factories import kst, make_application, make_course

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
    assert response.json() == {"errors": {"email": ["이미 이 교육에 진행 중인 신청이 있습니다."]}}
    assert Application.objects.count() == 1


@pytest.mark.parametrize("contact_date", ["2026-03-10", "2026-03-09"])
def test_app02_today_or_past_contact_date_is_400(client, course, contact_date):
    response = post(client, contact_date=contact_date)

    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["contact_date"]
    assert not Application.objects.exists()


def test_app02_tomorrow_contact_date_is_accepted(client, course):
    # 가장 이른 허용 날짜는 내일이다.
    response = post(client, contact_date="2026-03-11")

    assert response.status_code == 201
    assert Application.objects.get().contact_date == date(2026, 3, 11)


def test_app02_today_is_korean_date_just_after_midnight(client, course, frozen_today):
    # 한국 시간 3월 10일 00:30은 UTC로 3월 9일 15:30이다. "오늘"은 한국 날짜인 10일이다.
    frozen_today.move_to(kst(2026, 3, 10, 0, 30))

    today = post(client, contact_date="2026-03-10")
    tomorrow = post(client, contact_date="2026-03-11")

    # UTC 날짜(9일)로 세면 10일이 "내일"이 되어 접수된다.
    assert today.status_code == 400
    assert list(today.json()["errors"]) == ["contact_date"]
    assert tomorrow.status_code == 201


def test_app03_unpublished_course_is_400_on_course_field(client):
    make_course(slug="hidden", is_published=False)

    hidden = post(client, course="hidden")
    missing = post(client, course="no-such-course")

    assert hidden.status_code == 400
    assert list(hidden.json()["errors"]) == ["course"]
    assert missing.json() == hidden.json()
    assert not Application.objects.exists()


def test_app03_closed_course_is_400_as_non_field_error(client):
    make_course(slug="closed", application_deadline=date(2026, 3, 17))

    response = post(client, course="closed")

    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["non_field_errors"]
    assert not Application.objects.exists()


def test_app03_course_is_accepted_on_last_application_day(client):
    # 모집 마감이 3월 18일이면 마지막 연락 가능 날짜는 11일이고, 신청은 10일(오늘)까지 받는다.
    make_course(slug="last-day", application_deadline=date(2026, 3, 18))

    response = post(client, course="last-day", contact_date="2026-03-11")

    assert response.status_code == 201


def test_app03_deadline_is_korean_date_just_after_midnight(client, frozen_today):
    # 한국 시간 3월 11일 00:30은 UTC로 3월 10일 15:30이다. 신청을 받는 마지막 날(10일)은 지났다.
    make_course(slug="last-day", application_deadline=date(2026, 3, 18))
    frozen_today.move_to(kst(2026, 3, 11, 0, 30))

    response = post(client, course="last-day", contact_date="2026-03-13")

    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["non_field_errors"]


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
    # 다른 403과 구분되는 코드다. 화면은 message를 그대로 보여 준다.
    assert response.json()["code"] == "csrf_failed"
    assert response.json()["message"]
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


@pytest.mark.parametrize(
    "email",
    [
        "hong@한글.kr",  # 한글 도메인
        "hong@ex\u1c89mple.com",  # Python과 PostgreSQL의 소문자 변환이 다른 글자
        "hong@exämple.com",
    ],
)
def test_app07_non_ascii_email_is_400_on_email_field(client, course, email):
    response = post(client, email=email)

    assert response.status_code == 400
    assert response.json() == {"errors": {"email": ["영문 이메일 주소를 입력해 주세요."]}}
    assert not Application.objects.exists()


@pytest.mark.parametrize("name", ["홍길동\n당첨 안내", "홍\r길동", "홍\u2028길동", "홍\x1b길동"])
def test_app08_name_with_line_break_or_control_character_is_400(client, course, name):
    response = post(client, name=name)

    assert response.status_code == 400
    assert response.json() == {
        "errors": {"name": ["이름에는 글자와 띄어쓰기, 그리고 - ' · . 만 쓸 수 있습니다."]}
    }
    assert not Application.objects.exists()


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("당첨 http://evil.example", "이름에는 글자와 띄어쓰기, 그리고 - ' · . 만 쓸 수 있습니다."),
        ("scam@evil.example", "이름에는 글자와 띄어쓰기, 그리고 - ' · . 만 쓸 수 있습니다."),
        ("010-1234-5678", "이름에는 글자와 띄어쓰기, 그리고 - ' · . 만 쓸 수 있습니다."),
        ("evil.example 확인", "이름의 마침표 뒤에는 한 칸을 띄워 주세요."),
        ("www.evil.example 확인", "이름의 마침표 뒤에는 한 칸을 띄워 주세요."),
    ],
)
def test_app08_name_with_address_or_number_is_400(client, course, name, message):
    response = post(client, name=name)

    assert response.status_code == 400
    assert response.json() == {"errors": {"name": [message]}}
    assert not Application.objects.exists()


def test_app08_ordinary_names_are_accepted(client, course):
    for number, name in enumerate(["홍길동", "Mary-Jane O'Neil", "김 www 아님", "King Jr."]):
        response = post(client, name=name, email=f"n{number}@example.com")
        assert response.status_code == 201, response.content


def test_app09_contact_date_a_week_before_deadline_is_accepted(client):
    make_course(slug="python", application_deadline=date(2026, 6, 15))

    response = post(client, course="python", contact_date="2026-06-08")

    assert response.status_code == 201


def test_app09_contact_date_within_a_week_of_deadline_is_400(client):
    make_course(slug="python", application_deadline=date(2026, 6, 15))

    response = post(client, course="python", contact_date="2026-06-09")

    assert response.status_code == 400
    assert response.json() == {
        "errors": {
            "contact_date": ["연락 가능 날짜는 모집 마감 7일 전인 6월 8일까지 선택해 주세요."]
        }
    }
    assert not Application.objects.exists()


def test_app01_reapplying_after_closed_application_is_201(client, course):
    # 어제가 연락 가능 날짜였고 완료되지 않았다. 종료된 신청이라 다시 신청할 수 있다.
    make_application(course=course, email="hong@example.com", contact_date=date(2026, 3, 9))

    response = post(client)

    assert response.status_code == 201
    assert Application.objects.filter(email="hong@example.com").count() == 2


def test_app01_reapplying_with_another_date_while_active_is_400(client, course):
    make_application(course=course, email="hong@example.com", contact_date=date(2026, 3, 20))

    response = post(client, contact_date="2026-03-12")

    assert response.status_code == 400
    assert response.json() == {"errors": {"email": ["이미 이 교육에 진행 중인 신청이 있습니다."]}}

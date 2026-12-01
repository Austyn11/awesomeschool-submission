import logging

import pytest
import time_machine
from django.core.cache import cache

from accounts.forms import LOGIN_ERROR, EmailAuthenticationForm
from tests.factories import make_user

pytestmark = pytest.mark.django_db

LOGIN_URL = "/manage/login/"
THROTTLED = "로그인 시도가 너무 많습니다. 잠시 뒤 다시 시도해 주세요."


@pytest.fixture(autouse=True)
def clear_login_failures():
    """로그인 실패는 캐시에 센다. 앞 테스트가 센 것이 다음 테스트에 남지 않게 한다."""
    cache.clear()
    yield
    cache.clear()


def attempt(client, password="wrong-password", ip="203.0.113.7", email="staff@example.com"):
    return client.post(LOGIN_URL, {"username": email, "password": password}, REMOTE_ADDR=ip)


def login_errors(email, password):
    form = EmailAuthenticationForm(request=None, data={"username": email, "password": password})
    assert not form.is_valid()
    return form.non_field_errors()


def test_auth02_wrong_email_wrong_password_and_inactive_get_same_message():
    make_user(email="staff@example.com", password="right-password")
    make_user(email="gone@example.com", password="right-password", is_active=False)

    assert LOGIN_ERROR == "이메일 또는 비밀번호가 올바르지 않습니다"
    assert login_errors("nobody@example.com", "right-password") == [LOGIN_ERROR]
    assert login_errors("staff@example.com", "wrong-password") == [LOGIN_ERROR]
    assert login_errors("gone@example.com", "right-password") == [LOGIN_ERROR]


def test_login_accepts_email_in_any_case():
    user = make_user(email="staff@example.com", password="right-password")
    form = EmailAuthenticationForm(
        request=None, data={"username": " Staff@Example.com ", "password": "right-password"}
    )
    assert form.is_valid()
    assert form.get_user() == user


def test_login_view_redirects_to_manage_on_success(client):
    make_user(email="staff@example.com", password="right-password")
    response = client.post(
        "/manage/login/", {"username": "staff@example.com", "password": "right-password"}
    )
    assert response.status_code == 302
    assert response["Location"] == "/manage/"
    assert "_auth_user_id" in client.session


def test_logout_requires_post_and_redirects_to_login(staff_client):
    assert staff_client.get("/manage/logout/").status_code == 405
    assert "_auth_user_id" in staff_client.session

    response = staff_client.post("/manage/logout/")
    assert response.status_code == 302
    assert response["Location"] == "/manage/login/"
    assert "_auth_user_id" not in staff_client.session


def test_auth03_eleventh_attempt_after_ten_failures_is_refused(client):
    make_user(email="staff@example.com", password="right-password")

    # 열 번째 실패까지는 비밀번호를 검사하고 평소의 문구로 거절한다.
    for _ in range(10):
        response = attempt(client)
        assert response.status_code == 200
        assert LOGIN_ERROR in response.content.decode()
        assert THROTTLED not in response.content.decode()

    response = attempt(client)

    assert response.status_code == 429
    assert THROTTLED in response.content.decode()


def test_auth03_refused_attempt_does_not_check_the_password(client):
    make_user(email="staff@example.com", password="right-password")
    for _ in range(10):
        attempt(client)

    # 막힌 동안에는 맞는 비밀번호도 받지 않는다. 대입으로 맞는 값을 가려낼 수 없다.
    response = attempt(client, password="right-password")

    assert response.status_code == 429
    assert "_auth_user_id" not in client.session


def test_auth03_refusal_ends_when_the_window_passes(client):
    make_user(email="staff@example.com", password="right-password")
    with time_machine.travel("2026-03-10 09:00:00+09:00", tick=False) as traveller:
        for _ in range(10):
            attempt(client)
        traveller.move_to("2026-03-10 09:09:59+09:00")
        assert attempt(client).status_code == 429

        # 첫 실패에서 10분이 지나면 다시 받는다.
        traveller.move_to("2026-03-10 09:10:01+09:00")
        response = attempt(client, password="right-password")

        assert response.status_code == 302
        assert "_auth_user_id" in client.session


def test_auth03_other_address_is_not_affected(client):
    make_user(email="staff@example.com", password="right-password")
    for _ in range(10):
        attempt(client, ip="203.0.113.7")

    response = attempt(client, password="right-password", ip="203.0.113.8")

    assert response.status_code == 302


def test_auth03_successful_logins_are_not_counted(client):
    make_user(email="staff@example.com", password="right-password")

    for _ in range(12):
        assert attempt(client, password="right-password").status_code == 302
        client.logout()


def test_auth03_success_does_not_clear_counted_failures(client):
    # 대입하는 쪽이 자기 계정으로 한 번 로그인해 세던 값을 지울 수 없다.
    make_user(email="staff@example.com", password="right-password")
    for _ in range(9):
        attempt(client)
    assert attempt(client, password="right-password").status_code == 302
    client.logout()

    assert attempt(client).status_code == 200
    assert attempt(client).status_code == 429


def test_auth03_login_page_still_opens_while_refused(client):
    make_user(email="staff@example.com", password="right-password")
    for _ in range(10):
        attempt(client)

    assert client.get(LOGIN_URL, REMOTE_ADDR="203.0.113.7").status_code == 200


def test_auth03_log_has_no_address_or_email(client, caplog):
    caplog.set_level(logging.DEBUG)
    make_user(email="staff@example.com", password="right-password")

    for _ in range(11):
        attempt(client)

    ours = [record for record in caplog.records if record.name.startswith("accounts")]
    assert ours, "막은 것을 로그에 남긴다"
    text = " ".join(f"{record.getMessage()} {record.args!r}" for record in caplog.records)
    assert "203.0.113.7" not in text
    assert "staff@example.com" not in text

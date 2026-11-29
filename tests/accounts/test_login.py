import pytest

from accounts.forms import LOGIN_ERROR, EmailAuthenticationForm
from tests.factories import make_user

pytestmark = pytest.mark.django_db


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

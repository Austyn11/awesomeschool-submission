"""관리자 화면의 페이지(docs/spec.md 3절, 6절)."""

import pytest

from accounts.forms import LOGIN_ERROR
from tests.factories import make_application, make_user

pytestmark = pytest.mark.django_db

LIST_URL = "/manage/"
LOGIN_URL = "/manage/login/"
LOGOUT_URL = "/manage/logout/"


def detail_url(application) -> str:
    return f"/manage/applications/{application.pk}/"


def html(response) -> str:
    return response.content.decode()


# 접근


def test_auth01_list_page_redirects_anonymous_to_login(client):
    response = client.get(LIST_URL + "?status=received")
    assert response.status_code == 302
    assert response["Location"].startswith(LOGIN_URL + "?next=")


def test_auth01_detail_page_redirects_anonymous_to_login(client):
    application = make_application()
    response = client.get(detail_url(application))
    assert response.status_code == 302
    assert response["Location"].startswith(LOGIN_URL + "?next=")


def test_auth01_deactivated_staff_is_sent_to_login(staff_client, staff):
    application = make_application()
    assert staff_client.get(LIST_URL).status_code == 200

    staff.is_active = False
    staff.save()

    for url in (LIST_URL, detail_url(application)):
        response = staff_client.get(url)
        assert response.status_code == 302
        assert response["Location"].startswith(LOGIN_URL)


def test_login_page_renders_and_logs_in(client):
    make_user(email="staff@example.com", password="right-password")

    response = client.get(LOGIN_URL)
    assert response.status_code == 200
    page = html(response)
    assert 'name="username"' in page
    assert 'type="password"' in page
    assert "csrfmiddlewaretoken" in page

    # 실패 문구는 폼의 것을 그대로 보여 준다.
    response = client.post(LOGIN_URL, {"username": "staff@example.com", "password": "wrong"})
    assert response.status_code == 200
    assert LOGIN_ERROR in html(response)

    response = client.post(
        LOGIN_URL, {"username": "staff@example.com", "password": "right-password"}
    )
    assert response.status_code == 302
    assert response["Location"] == LIST_URL
    assert client.get(LIST_URL).status_code == 200


def test_logout_is_post_form_with_csrf(staff_client, staff):
    page = html(staff_client.get(LIST_URL))
    assert staff.name in page
    form_start = page.index(f'<form method="post" action="{LOGOUT_URL}"')
    form = page[form_start : page.index("</form>", form_start)]
    assert "csrfmiddlewaretoken" in form

    # 주소를 여는 것만으로는 로그아웃되지 않는다.
    assert staff_client.get(LOGOUT_URL).status_code == 405
    assert staff_client.get(LIST_URL).status_code == 200

    response = staff_client.post(LOGOUT_URL)
    assert response.status_code == 302
    assert staff_client.get(LIST_URL).status_code == 302

import pytest

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.accounts.urls")]


def test_auth01_anonymous_page_request_redirects_to_login(client):
    response = client.get("/page/")
    assert response.status_code == 302
    assert response["Location"] == "/manage/login/?next=/page/"


def test_auth01_anonymous_api_request_is_403(client):
    response = client.get("/api/staff/")
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


def test_auth01_staff_can_use_page_and_api(staff_client):
    assert staff_client.get("/page/").status_code == 200
    assert staff_client.get("/api/staff/").status_code == 200


def test_auth01_user_deactivated_after_login_is_rejected(staff, staff_client):
    staff.is_active = False
    staff.save()

    page = staff_client.get("/page/")
    assert page.status_code == 302
    assert page["Location"].startswith("/manage/login/")
    assert staff_client.get("/api/staff/").status_code == 403


def test_auth01_api_without_explicit_permission_defaults_to_staff_only(client):
    assert client.get("/api/default/").status_code == 403


def test_auth01_api_without_explicit_permission_allows_staff(staff_client):
    assert staff_client.get("/api/default/").status_code == 200

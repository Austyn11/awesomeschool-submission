"""담당자 화면과 담당자 전용 API의 응답은 브라우저가 저장하지 않는다(docs/spec.md 6절).

로그아웃한 뒤 뒤로 가기를 눌러도 신청자의 이름, 이메일, 주소가 든 화면이 다시 보이지
않게 한다.
"""

import pytest

from tests.factories import make_application

pytestmark = pytest.mark.django_db

STAFF_ADDRESSES = [
    "/manage/",
    "/api/v1/manage/applications/",
    "/api/v1/manage/applications/export.csv",
]


@pytest.mark.parametrize("address", STAFF_ADDRESSES)
def test_staff_responses_are_not_stored(staff_client, address):
    response = staff_client.get(address)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


def test_staff_detail_page_and_api_are_not_stored(staff_client):
    application = make_application()

    for address in (
        f"/manage/applications/{application.pk}/",
        f"/api/v1/manage/applications/{application.pk}/",
    ):
        response = staff_client.get(address)
        assert response.status_code == 200, address
        assert response.headers["Cache-Control"] == "no-store", address


@pytest.mark.parametrize(
    "address", ["/manage/", "/api/v1/manage/applications/", "/api/v1/exports/"]
)
def test_rejected_staff_requests_are_not_stored_either(client, address):
    # 로그인으로 보내는 응답과 403도 같다.
    response = client.get(address)

    assert response.status_code in (302, 403, 405)
    assert response.headers["Cache-Control"] == "no-store"


def test_login_page_is_not_stored(client):
    # 로그인 화면도 /manage/ 아래다. 주소로만 가른다.
    response = client.get("/manage/login/")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("address", ["/", "/api/v1/courses/", "/api/docs/", "/healthz"])
def test_public_responses_are_left_alone(client, address):
    response = client.get(address)

    assert response.status_code == 200
    assert "no-store" not in response.headers.get("Cache-Control", "")

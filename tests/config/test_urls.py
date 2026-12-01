"""주소마다 연결된 뷰 클래스를 확인한다.

응답이 아니라 연결된 클래스를 본다. 갈래가 내용을 채워도 깨지지 않는다.
갈래는 이 표의 주소, 클래스 이름, 주소의 이름을 바꾸지 않는다.
"""

import pytest
from django.urls import Resolver404, resolve, reverse

# (주소, 뷰 클래스가 있는 모듈, 클래스 이름, 주소의 이름, reverse의 인자)
ROUTES = [
    ("/", "portal.views", "CourseListPageView", "portal:course-list", {}),
    (
        "/courses/ai-basics/",
        "portal.views",
        "CourseDetailPageView",
        "portal:course-detail",
        {"slug": "ai-basics"},
    ),
    ("/manage/", "backoffice.views", "ApplicationListPageView", "backoffice:application-list", {}),
    (
        "/manage/applications/7/",
        "backoffice.views",
        "ApplicationDetailPageView",
        "backoffice:application-detail",
        {"pk": 7},
    ),
    ("/manage/login/", "accounts.views", "LoginView", "login", {}),
    ("/manage/logout/", "django.contrib.auth.views", "LogoutView", "logout", {}),
    ("/api/v1/courses/", "courses.api", "CourseListAPIView", "api-course-list", {}),
    (
        "/api/v1/courses/ai-basics/",
        "courses.api",
        "CourseDetailAPIView",
        "api-course-detail",
        {"slug": "ai-basics"},
    ),
    (
        "/api/v1/applications/",
        "applications.api.public",
        "ApplicationCreateAPIView",
        "api-application-create",
        {},
    ),
    (
        "/api/v1/manage/applications/",
        "applications.api.manage",
        "ApplicationListAPIView",
        "api-manage-application-list",
        {},
    ),
    (
        "/api/v1/manage/applications/7/",
        "applications.api.manage",
        "ApplicationDetailAPIView",
        "api-manage-application-detail",
        {"pk": 7},
    ),
    (
        "/api/v1/manage/applications/7/notice/",
        "applications.api.manage",
        "ApplicationNoticeAPIView",
        "api-manage-application-notice",
        {"pk": 7},
    ),
    (
        "/api/v1/manage/applications/notices/",
        "applications.api.manage",
        "ApplicationBulkNoticeAPIView",
        "api-manage-application-bulk-notice",
        {},
    ),
    ("/api/v1/exports/", "exports.api", "ExportJobCreateAPIView", "api-export-create", {}),
    ("/api/schema/", "drf_spectacular.views", "SpectacularAPIView", "api-schema", {}),
    ("/api/docs/", "drf_spectacular.views", "SpectacularSwaggerView", "api-docs", {}),
]

IDS = [route[0] for route in ROUTES]


@pytest.mark.parametrize("route", ROUTES, ids=IDS)
def test_each_address_resolves_to_its_view_class(route):
    address, module, class_name, _, _ = route
    view_class = resolve(address).func.view_class
    assert (view_class.__module__, view_class.__name__) == (module, class_name)


@pytest.mark.parametrize("route", ROUTES, ids=IDS)
def test_each_address_name_reverses_to_its_address(route):
    address, _, _, name, kwargs = route
    assert reverse(name, kwargs=kwargs) == address


def test_csv_download_address_is_gone():
    # 내보내기는 Sheets 하나다(docs/spec.md 10절). 파일로 내려받는 주소는 없다.
    with pytest.raises(Resolver404):
        resolve("/api/v1/manage/applications/export.csv")


def test_manage_api_placeholders_reject_anonymous_requests(client):
    assert client.get("/api/v1/manage/applications/").status_code == 403
    assert client.post("/api/v1/exports/").status_code == 403


def test_export_job_has_no_lookup_address():
    # 내보내기는 요청 안에서 끝나고 결과를 그 응답으로 돌려준다. 따로 물어볼 주소가 없다.
    with pytest.raises(Resolver404):
        resolve("/api/v1/exports/7/")


@pytest.mark.django_db
def test_no_admin_urls(client):
    assert client.get("/admin/").status_code == 404


def test_media_is_served_by_django_only_in_debug():
    # 개발 서버에서만 Django가 업로드 이미지를 준다. 컨테이너에서는 Nginx가 준다.
    from config.urls import media_urlpatterns

    assert media_urlpatterns(debug=False) == []
    patterns = media_urlpatterns(debug=True)
    assert len(patterns) == 1
    assert patterns[0].pattern.match("media/courses/sample.png")


@pytest.mark.django_db
def test_unknown_page_gets_korean_not_found_page(client):
    response = client.get("/no-such-page/")

    assert response.status_code == 404
    page = response.content.decode()
    assert "찾을 수 없습니다" in page
    # 돌아갈 곳을 준다.
    assert 'href="/"' in page
    assert "Not Found" not in page


@pytest.mark.django_db
@pytest.mark.parametrize(
    "address",
    ["/api/v1/nope/", "/api/nope", "/api/v1/manage/applications/export.csv", "/api/v1/exports/7/"],
)
def test_unknown_api_address_gets_json_not_found(client, address):
    # API의 오류는 주소가 없을 때도 같은 모양이다(docs/spec.md 7절 "오류 응답").
    response = client.get(address)

    assert response.status_code == 404
    assert response["Content-Type"] == "application/json"
    assert response.json() == {"code": "not_found", "message": "요청한 데이터를 찾을 수 없습니다."}


@pytest.mark.django_db
def test_unknown_api_address_is_json_for_other_methods_too(client):
    response = client.post("/api/v1/nope/", data={}, content_type="application/json")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"

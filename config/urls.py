"""주소 설정. 갈래별 주소 파일을 불러온다.

주소와 뷰 클래스의 이름은 여기와 각 주소 파일에서 정했다. 갈래는 내용만 채운다.
"""

from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from exports.api import ApplicationCsvExportView

urlpatterns = [
    # 화면
    path("", include("portal.urls")),
    path("manage/", include("accounts.urls")),
    path("manage/", include("backoffice.urls")),
    # 공개 API
    path("api/v1/courses/", include("courses.api_urls")),
    path("api/v1/applications/", include("applications.api.public_urls")),
    # 담당자 전용 API.
    # export.csv는 신청 목록의 주소 아래에 있지만 뷰는 위층인 내보내기 앱에 있다.
    # 신청 앱이 내보내기 앱을 가져오지 않도록 여기서 먼저 건다.
    path(
        "api/v1/manage/applications/export.csv",
        ApplicationCsvExportView.as_view(),
        name="api-manage-application-export-csv",
    ),
    path("api/v1/manage/applications/", include("applications.api.manage_urls")),
    path("api/v1/exports/", include("exports.urls")),
    # API 문서
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
]

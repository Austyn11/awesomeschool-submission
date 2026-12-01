"""담당자 전용 신청 API의 주소."""

from django.urls import path

from . import manage

urlpatterns = [
    path("", manage.ApplicationListAPIView.as_view(), name="api-manage-application-list"),
    path(
        "notices/",
        manage.ApplicationBulkNoticeAPIView.as_view(),
        name="api-manage-application-bulk-notice",
    ),
    path(
        "<int:pk>/",
        manage.ApplicationDetailAPIView.as_view(),
        name="api-manage-application-detail",
    ),
    path(
        "<int:pk>/notice/",
        manage.ApplicationNoticeAPIView.as_view(),
        name="api-manage-application-notice",
    ),
]

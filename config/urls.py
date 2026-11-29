"""주소 설정. 갈래별 주소 파일을 불러온다."""

from django.urls import include, path

urlpatterns = [
    path("manage/", include("accounts.urls")),
]

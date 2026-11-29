"""접근 검사를 확인하는 테스트용 화면과 API."""

from django.http import HttpResponse
from django.urls import include, path
from django.views import View
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.access import IsStaff, StaffRequiredMixin


class StaffPage(StaffRequiredMixin, View):
    def get(self, request):
        return HttpResponse("ok")


class StaffAPI(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        return Response({})


class DefaultPermissionAPI(APIView):
    def get(self, request):
        return Response({})


urlpatterns = [
    path("manage/", include("accounts.urls")),
    path("page/", StaffPage.as_view()),
    path("api/staff/", StaffAPI.as_view()),
    path("api/default/", DefaultPermissionAPI.as_view()),
]

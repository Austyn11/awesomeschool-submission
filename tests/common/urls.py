"""예외를 던지기만 하는 테스트용 뷰."""

from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpResponse
from django.urls import path
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.exceptions import MethodNotAllowed, ParseError, Throttled, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.errors import Conflict, ValidationFailed
from tests.factories import make_application


def raising(make_exception):
    class RaisingView(APIView):
        permission_classes = [AllowAny]

        def get(self, request):
            raise make_exception()

    return RaisingView.as_view()


class SampleSerializer(serializers.Serializer):
    email = serializers.EmailField()


class SerializerView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        SampleSerializer(data=request.query_params).is_valid(raise_exception=True)
        return Response({})


class StaffWriteView(APIView):
    """로그인한 담당자가 쓰는 API. 세션 인증이 CSRF를 직접 본다."""

    def post(self, request):
        return Response({}, status=201)


@method_decorator(csrf_protect, name="dispatch")
class CsrfProtectedPublicView(APIView):
    """비회원이 쓰는 API. 세션 인증이 CSRF를 보지 않으므로 뷰가 따로 켠다."""

    permission_classes = [AllowAny]

    def post(self, request):
        return Response({}, status=201)


@csrf_protect
def csrf_protected_page(request):
    return HttpResponse("ok")


class ProtectedView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({})


def database_error(request):
    """잡히지 않은 DB 오류. PostgreSQL의 오류 문구에는 실패한 행의 값이 실린다."""
    make_application(name="김비밀", email="SECRET@example.com", address="서울시 비밀로 1")
    return HttpResponse("ok")


def crash(request):
    raise RuntimeError("secret@example.com 을 처리하지 못했다")


handler500 = "common.views.server_error"

urlpatterns = [
    path("api/database-error/", database_error),
    path("api/crash/", crash),
    path("crash-page/", crash),
    path("api/csrf-protected/", CsrfProtectedPublicView.as_view()),
    path("api/staff-write/", StaffWriteView.as_view()),
    path("csrf-protected-page/", csrf_protected_page),
    path("validation-failed/", raising(lambda: ValidationFailed({"email": ["x"]}))),
    path("serializer/", SerializerView.as_view()),
    path("list-error/", raising(lambda: ValidationError(["x"]))),
    path("conflict/", raising(lambda: Conflict("export_in_progress", "m", {"job_id": 7}))),
    path("missing/", raising(lambda: ObjectDoesNotExist())),
    path("protected/", ProtectedView.as_view()),
    path("throttled/", raising(lambda: Throttled(wait=30))),
    path("not-allowed/", raising(lambda: MethodNotAllowed("GET"))),
    path("parse-error/", raising(lambda: ParseError())),
]

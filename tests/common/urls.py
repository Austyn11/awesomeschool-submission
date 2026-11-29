"""예외를 던지기만 하는 테스트용 뷰."""

from django.core.exceptions import ObjectDoesNotExist
from django.urls import path
from rest_framework import serializers
from rest_framework.exceptions import MethodNotAllowed, ParseError, Throttled, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.errors import Conflict, ValidationFailed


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


class ProtectedView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({})


urlpatterns = [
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

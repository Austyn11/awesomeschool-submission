"""신청 접수 API(공개). 공개 API는 뷰가 AllowAny를 명시한다.

형식은 시리얼라이저가, 업무 규칙은 서비스가 본다. 뷰는 둘을 잇기만 한다.
오류 응답은 공통 처리(common.api)가 만든다.
"""

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from applications.services import create_application
from courses.serializers import PublicErrorSerializer

from .serializers_public import (
    ApplicationCreatedSerializer,
    ApplicationCreateSerializer,
    PublicFieldErrorsSerializer,
)


class ApplicationCreateThrottle(AnonRateThrottle):
    """IP 기준 요청 수 제한(docs/spec.md 5절 "자동 제출 줄이기").

    검증에 실패한 요청도 센다. 간단한 자동 제출을 줄이는 수단이고, 공격을 막는 장치가 아니다.
    """

    scope = "application_create"

    def get_rate(self):
        # 바탕 클래스는 불러올 때의 설정을 붙잡아 둔다. 지금의 설정을 읽는다.
        return api_settings.DEFAULT_THROTTLE_RATES[self.scope]


# DRF의 세션 인증은 로그인하지 않은 요청의 CSRF를 보지 않는다. 비회원이 쓰는 API라 따로 건다.
# 실패하면 설정의 CSRF_FAILURE_VIEW(common.api.csrf_failure)가 다른 403과 같은 본문으로 답한다.
@method_decorator(csrf_protect, name="dispatch")
class ApplicationCreateAPIView(APIView):
    """POST 신청 접수"""

    permission_classes = [AllowAny]
    throttle_classes = [ApplicationCreateThrottle]

    @extend_schema(
        summary="신청 접수",
        description=(
            "비회원이 교육에 신청한다. 연락 가능 날짜의 안내가 함께 예약된다. "
            "CSRF 토큰이 필요하고, IP 기준 요청 수 제한이 있다."
        ),
        request=ApplicationCreateSerializer,
        responses={
            201: ApplicationCreatedSerializer,
            400: PublicFieldErrorsSerializer,
            403: PublicErrorSerializer,
            429: PublicErrorSerializer,
        },
    )
    def post(self, request):
        serializer = ApplicationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        application = create_application(
            course_slug=data["course"],
            name=data["name"],
            email=data["email"],
            address=data["address"],
            contact_date=data["contact_date"],
            consented=data["consented"],
        )

        body = ApplicationCreatedSerializer(
            {"course": data["course"], "contact_date": application.contact_date}
        ).data
        return Response(body, status=status.HTTP_201_CREATED)

"""담당자 전용 신청 API.

권한은 기본값(IsStaff)이다. 읽기와 쓰기는 조회 함수와 서비스가 한다. 뷰는 형식을 검증한
값을 넘기고 결과를 응답으로 바꾸기만 한다. 오류의 응답은 공통 처리(common.api)가 만든다.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import selectors
from ..models import Application
from .serializers_manage import (
    ApplicationDetailSerializer,
    ApplicationPageSerializer,
    ApplicationSerializer,
    ErrorSerializer,
    ValidationErrorSerializer,
)

TAG = "신청 관리"

LIST_PARAMETERS = [
    OpenApiParameter("course", str, description="교육의 슬러그"),
    OpenApiParameter("status", str, enum=Application.Status.values, description="상태"),
    OpenApiParameter(
        "contact_date_from",
        str,
        description="연락 가능 날짜의 시작(YYYY-MM-DD). 그 날짜를 포함한다",
    ),
    OpenApiParameter(
        "contact_date_to", str, description="연락 가능 날짜의 끝(YYYY-MM-DD). 그 날짜를 포함한다"
    ),
    OpenApiParameter("q", str, description="이름과 이메일 검색어"),
    OpenApiParameter(
        "ordering",
        str,
        enum=selectors.ORDERING_CHOICES,
        description="정렬. 기본은 최근 접수 순(-created_at)",
    ),
    OpenApiParameter(
        "mail",
        str,
        enum=selectors.MAIL_FILTERS,
        description="안내의 상태. missed는 미발송, failed는 실패",
    ),
    OpenApiParameter("page", int, description="페이지 번호. 한 페이지는 20건이다"),
]


class ApplicationListPagination(PageNumberPagination):
    """한 페이지 20건. 페이지 크기를 바꾸는 파라미터는 받지 않는다. 없는 페이지는 404다."""

    page_size = 20


class ApplicationListAPIView(APIView):
    """GET 신청 목록"""

    @extend_schema(
        operation_id="manage_applications_list",
        summary="신청 목록을 조회한다(검색, 필터, 정렬, 페이지)",
        tags=[TAG],
        parameters=LIST_PARAMETERS,
        responses={
            200: ApplicationPageSerializer,
            400: ValidationErrorSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
        },
    )
    def get(self, request):
        # 조회 조건은 해석하지 않고 그대로 넘긴다. 화면, CSV, Sheets와 같은 해석을 쓴다.
        applications = selectors.list_applications(request.GET)
        paginator = ApplicationListPagination()
        page = paginator.paginate_queryset(applications, request, view=self)
        return paginator.get_paginated_response(ApplicationSerializer(page, many=True).data)


class ApplicationDetailAPIView(APIView):
    """GET 상세, PATCH 수정과 상태 변경, DELETE 삭제"""

    @extend_schema(
        operation_id="manage_applications_retrieve",
        summary="신청 한 건과 상태 이력, 안내 기록을 조회한다",
        tags=[TAG],
        responses={200: ApplicationDetailSerializer, 403: ErrorSerializer, 404: ErrorSerializer},
    )
    def get(self, request, pk):
        return Response(ApplicationDetailSerializer(selectors.get_application(pk)).data)


class ApplicationNoticeAPIView(APIView):
    """POST 안내 수동 발송 요청"""


class ApplicationBulkNoticeAPIView(APIView):
    """POST 여러 건 수동 발송 요청"""

"""담당자 전용 신청 API.

권한은 기본값(IsStaff)이다. 읽기와 쓰기는 조회 함수와 서비스가 한다. 뷰는 형식을 검증한
값을 넘기고 결과를 응답으로 바꾸기만 한다. 오류의 응답은 공통 처리(common.api)가 만든다.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from common.serializers import ErrorSerializer, FieldErrorsSerializer

from .. import selectors, services, tasks
from .serializers_manage import (
    ApplicationDetailSerializer,
    ApplicationPageSerializer,
    ApplicationSerializer,
    ApplicationUpdateSerializer,
    BulkNoticeRequestSerializer,
    BulkNoticeResultSerializer,
    NoticeRequestSerializer,
    NoticeStateSerializer,
)

TAG = "신청 관리"

LIST_PARAMETERS = [
    OpenApiParameter("course", str, description="교육의 슬러그"),
    OpenApiParameter(
        "status",
        str,
        enum=list(selectors.SHOWN_STATUS_VALUES),
        description="보이는 상태. closed는 미처리(완료되지 않은 채 연락 가능 날짜가 지난 신청)",
    ),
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
    # DRF의 기본값은 page=last를 마지막 페이지로 답한다. 숫자가 아닌 값은 모두 404로 둔다.
    last_page_strings = ()


class ApplicationListAPIView(APIView):
    """GET 신청 목록"""

    @extend_schema(
        operation_id="manage_applications_list",
        summary="신청 목록을 조회한다(검색, 필터, 정렬, 페이지)",
        tags=[TAG],
        parameters=LIST_PARAMETERS,
        responses={
            200: ApplicationPageSerializer,
            400: FieldErrorsSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
        },
    )
    def get(self, request):
        # 조회 조건은 해석하지 않고 그대로 넘긴다. 화면, Sheets와 같은 해석을 쓴다.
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

    @extend_schema(
        operation_id="manage_applications_update",
        summary="신청의 내용을 고치고 상태를 바꾼다. 온 항목만 고친다",
        description=(
            "409의 코드는 application_closed(미처리 신청), "
            "contact_date_passed(날짜가 지난 완료 신청의 날짜나 상태)다."
        ),
        tags=[TAG],
        request=ApplicationUpdateSerializer,
        responses={
            200: ApplicationDetailSerializer,
            400: FieldErrorsSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
            409: ErrorSerializer,
        },
    )
    def patch(self, request, pk):
        serializer = ApplicationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        changes = dict(serializer.validated_data)
        note = changes.pop("note", "")
        services.update_application(
            application_id=pk, actor=request.user, changes=changes, note=note
        )
        # 고친 뒤의 값을 다시 읽는다. 안내의 값과 기록이 서버의 것과 같다.
        return Response(ApplicationDetailSerializer(selectors.get_application(pk)).data)

    @extend_schema(
        operation_id="manage_applications_destroy",
        summary="신청을 지운다. 되돌릴 수 없다",
        tags=[TAG],
        responses={204: None, 403: ErrorSerializer, 404: ErrorSerializer},
    )
    def delete(self, request, pk):
        services.delete_application(application_id=pk, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApplicationNoticeAPIView(APIView):
    """POST 안내 수동 발송 요청"""

    @extend_schema(
        operation_id="manage_applications_notice_create",
        summary="안내의 수동 발송을 요청한다. 바로 발송 작업에 넘긴다",
        tags=[TAG],
        request=NoticeRequestSerializer,
        responses={
            202: NoticeStateSerializer,
            400: FieldErrorsSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
            409: ErrorSerializer,
        },
    )
    def post(self, request, pk):
        serializer = NoticeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        notice = services.request_manual_notice(
            application_id=pk,
            actor=request.user,
            confirm_resend=serializer.validated_data["confirm_resend"],
        )
        # 서비스가 끝났으므로 기록의 저장은 확정됐다. 바로 큐에 넣는다. 넣지 못해도 요청은
        # 성공이고, 대기로 남은 기록을 다음 정기 실행이 보낸다.
        tasks.enqueue_contact_notices([notice.pk])
        state = selectors.notice_state(selectors.get_application(pk))
        body = {"notice_state": state, "notice_label": selectors.NOTICE_STATE_LABELS[state]}
        return Response(body, status=status.HTTP_202_ACCEPTED)


class ApplicationBulkNoticeAPIView(APIView):
    """POST 여러 건 수동 발송 요청"""

    @extend_schema(
        operation_id="manage_applications_notices_create",
        summary="여러 신청의 수동 발송을 요청한다. 미발송과 실패만 받고 나머지는 건너뛴다",
        tags=[TAG],
        request=BulkNoticeRequestSerializer,
        responses={
            202: BulkNoticeResultSerializer,
            400: FieldErrorsSerializer,
            403: ErrorSerializer,
        },
    )
    def post(self, request):
        serializer = BulkNoticeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.request_manual_notices(
            application_ids=serializer.validated_data["application_ids"], actor=request.user
        )
        tasks.enqueue_contact_notices(result.notice_ids)
        body = {"requested": result.requested, "skipped": result.skipped}
        return Response(body, status=status.HTTP_202_ACCEPTED)

"""내보내기 API(담당자 전용).

권한은 설정의 기본값(담당자 전용)을 쓴다. 클래스 이름과 주소의 이름은 0단계가 정했다.
"""

from django.http import StreamingHttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from applications.selectors import list_applications

from .csv import stream_csv
from .serializers import (
    ExportErrorSerializer,
    ExportFieldErrorsSerializer,
    ExportJobSerializer,
    ExportRequestSerializer,
)
from .services import export_to_sheets, get_export_job

# 목록 화면과 같은 조회 조건(docs/spec.md 7절 "목록 조회 파라미터"). page는 쓰지 않는다.
LIST_PARAMETERS = [
    OpenApiParameter("course", str, description="교육의 슬러그"),
    OpenApiParameter("status", str, description="상태"),
    OpenApiParameter("contact_date_from", str, description="연락 가능 날짜의 시작(포함)"),
    OpenApiParameter("contact_date_to", str, description="연락 가능 날짜의 끝(포함)"),
    OpenApiParameter("q", str, description="이름과 이메일 검색어"),
    OpenApiParameter("mail", str, description="안내의 상태. missed 또는 failed"),
    OpenApiParameter("ordering", str, description="정렬. 허용 목록 안의 값"),
]


class ApplicationCsvExportView(APIView):
    """GET 지금의 필터 결과를 CSV로 내려받기"""

    @extend_schema(
        summary="조건에 맞는 신청 전체를 CSV로 내려받는다",
        parameters=LIST_PARAMETERS,
        responses={
            (200, "text/csv"): OpenApiTypes.STR,
            400: ExportFieldErrorsSerializer,
            403: ExportErrorSerializer,
        },
    )
    def get(self, request):
        # 조회 조건의 검증과 첫 쿼리는 응답을 만들기 전에 끝난다(stream_csv가 첫 조각을 미리
        # 읽는다). 흘려보내기 시작한 뒤에는 상태 코드를 바꿀 수 없다.
        queryset = list_applications(request.GET)
        lines = stream_csv(queryset)
        response = StreamingHttpResponse(lines, content_type="text/csv; charset=utf-8")
        filename = f"applications-{timezone.localdate():%Y%m%d}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ExportJobCreateAPIView(APIView):
    """POST Sheets 내보내기 작업 생성"""

    @extend_schema(
        summary="Sheets 내보내기를 실행하고 그 기록을 돌려준다",
        description=(
            "요청 안에서 바로 실행한다. 쓰기에 실패해도 201이고 기록의 상태가 실패다. "
            "대상 스프레드시트는 서버의 설정으로 정한다. "
            "409의 코드는 sheets_not_configured(설정 없음), export_in_progress(진행 중)다."
        ),
        request=ExportRequestSerializer,
        responses={
            201: ExportJobSerializer,
            400: ExportFieldErrorsSerializer,
            403: ExportErrorSerializer,
            409: ExportErrorSerializer,
        },
    )
    def post(self, request):
        # 이 요청을 트랜잭션으로 묶지 않는다. 서비스가 기록을 커밋한 뒤 Google을 부른다.
        serializer = ExportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = export_to_sheets(actor=request.user, filters=serializer.validated_data)
        return Response(ExportJobSerializer(job).data, status=status.HTTP_201_CREATED)


class ExportJobDetailAPIView(APIView):
    """GET Sheets 내보내기 작업의 상태"""

    @extend_schema(
        summary="Sheets 내보내기 기록 한 건을 조회한다",
        responses={
            200: ExportJobSerializer,
            403: ExportErrorSerializer,
            404: ExportErrorSerializer,
        },
    )
    def get(self, request, pk: int):
        return Response(ExportJobSerializer(get_export_job(pk)).data)

"""내보내기 API(담당자 전용).

권한은 설정의 기본값(담당자 전용)을 쓴다. 클래스 이름과 주소의 이름은 0단계가 정했다.
"""

from django.http import StreamingHttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.views import APIView

from applications.selectors import list_applications

from .csv import stream_csv
from .serializers import ErrorSerializer, FieldErrorsSerializer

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
            400: FieldErrorsSerializer,
            403: ErrorSerializer,
        },
    )
    def get(self, request):
        # 조회 조건의 검증은 여기서 끝난다. 흘려보내기 시작한 뒤에는 상태 코드를 바꿀 수 없다.
        queryset = list_applications(request.GET)
        response = StreamingHttpResponse(
            stream_csv(queryset), content_type="text/csv; charset=utf-8"
        )
        filename = f"applications-{timezone.localdate():%Y%m%d}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ExportJobCreateAPIView(APIView):
    """POST Sheets 내보내기 작업 생성"""


class ExportJobDetailAPIView(APIView):
    """GET Sheets 내보내기 작업의 상태"""

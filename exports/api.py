"""내보내기 API(담당자 전용).

권한은 설정의 기본값(담당자 전용)을 쓴다. 클래스 이름과 주소의 이름은 0단계가 정했다.
"""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from common.serializers import ErrorSerializer, FieldErrorsSerializer

from .serializers import ExportConflictSerializer, ExportJobSerializer, ExportRequestSerializer
from .services import export_to_sheets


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
            400: FieldErrorsSerializer,
            403: ErrorSerializer,
            409: ExportConflictSerializer,
        },
    )
    def post(self, request):
        # 이 요청을 트랜잭션으로 묶지 않는다. 서비스가 기록을 커밋한 뒤 Google을 부른다.
        serializer = ExportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = export_to_sheets(actor=request.user, filters=serializer.validated_data)
        return Response(ExportJobSerializer(job).data, status=status.HTTP_201_CREATED)

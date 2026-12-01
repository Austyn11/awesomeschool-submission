"""내보내기 API의 시리얼라이저."""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from common.serializers import ErrorSerializer

from .models import ExportJob
from .services import failure_message


class ExportRequestSerializer(serializers.Serializer):
    """Sheets 내보내기의 조건. 교육, 상태, 연락 가능 날짜의 범위만 받는다.

    값의 해석과 검증은 목록과 같은 조회 함수(list_applications)가 한다. 여기서는 이름만
    거른다. 검색어와 대상 스프레드시트처럼 그 밖의 이름은 버린다.
    """

    course = serializers.CharField(required=False, allow_blank=True, help_text="교육의 슬러그")
    status = serializers.CharField(required=False, allow_blank=True, help_text="상태")
    contact_date_from = serializers.CharField(
        required=False, allow_blank=True, help_text="연락 가능 날짜의 시작(포함). YYYY-MM-DD"
    )
    contact_date_to = serializers.CharField(
        required=False, allow_blank=True, help_text="연락 가능 날짜의 끝(포함). YYYY-MM-DD"
    )


class ExportJobSerializer(serializers.ModelSerializer):
    """내보내기 기록의 표현."""

    status_label = serializers.CharField(source="get_status_display", help_text="상태의 문구")
    message = serializers.SerializerMethodField(
        help_text="실패일 때 화면에 보여 줄 문구. 실패가 아니면 빈 문자열"
    )

    class Meta:
        model = ExportJob
        fields = [
            "id",
            "status",
            "status_label",
            "row_count",
            "result_url",
            "error_kind",
            "message",
            "created_at",
            "finished_at",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField())
    def get_message(self, job: ExportJob) -> str:
        if job.status != ExportJob.Status.FAILED:
            return ""
        return failure_message(job.error_kind)


class ExportConflictSerializer(ErrorSerializer):
    """409의 본문. 공통의 모양에 진행 중인 기록의 번호가 붙는다. API 문서에 쓴다."""

    job_id = serializers.IntegerField(
        required=False, help_text="진행 중인 내보내기 기록의 번호. export_in_progress일 때만 있다."
    )

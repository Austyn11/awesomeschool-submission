"""담당자 전용 신청 API의 시리얼라이저.

출력은 읽기 전용이다. 입력은 일반 Serializer로 형식만 본다. 저장은 서비스가 한다.
"""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .. import selectors
from ..models import (
    FAILURE_TONE_LABELS,
    Application,
    ApplicationStatusLog,
    ContactNotice,
    failure_tone_of,
)
from ..validators import validate_email_is_ascii, validate_person_name

NOTICE_STATE_FIELD = serializers.ChoiceField(choices=list(selectors.NOTICE_STATE_LABELS))
FAILURE_TONE_FIELD = serializers.ChoiceField(choices=list(FAILURE_TONE_LABELS), allow_null=True)

# 문서의 열거형 이름은 입력란의 이름에서 나온다. 같은 값의 묶음이 다른 이름으로 또 나오거나
# (from_status, to_status, failure_tone) 같은 이름이 다른 묶음을 가리키면(안내 기록의 status)
# 문서 생성이 경고를 낸다. 그런 입력란은 문자열로 적고 값을 설명에 둔다.
STATUS_VALUES = ", ".join(Application.Status.values)
NOTICE_STATUS_VALUES = ", ".join(ContactNotice.Status.values)
FAILURE_TONE_VALUES = ", ".join(FAILURE_TONE_LABELS)


# 출력


class ApplicationCourseSerializer(serializers.Serializer):
    slug = serializers.SlugField()
    title = serializers.CharField()


class ApplicationSerializer(serializers.ModelSerializer):
    """신청의 표현. 목록의 행과 상세가 같다.

    안내의 값은 조회 함수가 붙인 주석에서 읽는다. 여기서 다시 계산하지 않는다.
    """

    course = ApplicationCourseSerializer(read_only=True)
    status_label = serializers.SerializerMethodField()
    is_closed = serializers.SerializerMethodField()
    notice_state = serializers.SerializerMethodField()
    notice_label = serializers.SerializerMethodField()
    notice_failure_tone = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = [
            "id",
            "course",
            "name",
            "email",
            "address",
            "contact_date",
            "status",
            "status_label",
            "is_closed",
            "notice_state",
            "notice_label",
            "notice_failure_tone",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    @extend_schema_field(
        serializers.CharField(help_text="화면의 상태 문구. 미처리 신청은 저장된 상태 대신 미처리")
    )
    def get_status_label(self, application) -> str:
        return selectors.status_label(application)

    @extend_schema_field(
        serializers.BooleanField(
            help_text="미처리 신청인가. 완료되지 않은 채 연락 가능 날짜가 지났다. 고칠 수 없다"
        )
    )
    def get_is_closed(self, application) -> bool:
        return application.is_closed

    @extend_schema_field(NOTICE_STATE_FIELD)
    def get_notice_state(self, application) -> str:
        return selectors.notice_state(application)

    @extend_schema_field(serializers.CharField(allow_blank=True))
    def get_notice_label(self, application) -> str:
        return selectors.NOTICE_STATE_LABELS[selectors.notice_state(application)]

    @extend_schema_field(FAILURE_TONE_FIELD)
    def get_notice_failure_tone(self, application) -> str | None:
        """실패의 종류. 안내의 값이 실패일 때만 있다. 오류 종류의 원문은 내보내지 않는다."""
        if selectors.notice_state(application) != "failed":
            return None
        return failure_tone_of(application.notice_error_kind)


class StatusLogSerializer(serializers.ModelSerializer):
    from_status = serializers.CharField(help_text=f"이전 상태({STATUS_VALUES})")
    to_status = serializers.CharField(help_text=f"새 상태({STATUS_VALUES})")
    changed_by = serializers.StringRelatedField(help_text="바꾼 담당자의 이름")

    class Meta:
        model = ApplicationStatusLog
        fields = ["from_status", "to_status", "changed_by", "note", "created_at"]
        read_only_fields = fields


class ContactNoticeSerializer(serializers.ModelSerializer):
    status = serializers.CharField(help_text=f"결과({NOTICE_STATUS_VALUES})")
    requested_by = serializers.StringRelatedField(
        allow_null=True, help_text="누른 담당자의 이름. 자동 안내는 null"
    )
    failure_tone = serializers.SerializerMethodField()

    class Meta:
        model = ContactNotice
        fields = [
            "kind",
            "status",
            "target_date",
            "requested_by",
            "attempts",
            "sent_at",
            "failure_tone",
            "created_at",
        ]
        read_only_fields = fields

    @extend_schema_field(
        serializers.CharField(
            allow_null=True, help_text=f"실패의 종류({FAILURE_TONE_VALUES}). 실패가 아니면 null"
        )
    )
    def get_failure_tone(self, notice) -> str | None:
        return notice.failure_tone()


class ApplicationDetailSerializer(ApplicationSerializer):
    """상세. 신청의 표현에 상태 이력과 안내 기록을 더한다. 최근 것이 먼저다."""

    status_logs = serializers.SerializerMethodField()
    contact_notices = serializers.SerializerMethodField()

    class Meta(ApplicationSerializer.Meta):
        fields = [*ApplicationSerializer.Meta.fields, "status_logs", "contact_notices"]
        read_only_fields = fields

    @extend_schema_field(StatusLogSerializer(many=True))
    def get_status_logs(self, application) -> list:
        return StatusLogSerializer(selectors.status_logs_of(application), many=True).data

    @extend_schema_field(ContactNoticeSerializer(many=True))
    def get_contact_notices(self, application) -> list:
        return ContactNoticeSerializer(selectors.contact_notices_of(application), many=True).data


class ApplicationPageSerializer(serializers.Serializer):
    """목록의 응답. DRF의 PageNumberPagination이 내는 모양이다. 문서에 적는 데 쓴다."""

    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ApplicationSerializer(many=True)


# 입력. 형식만 본다. 업무 규칙(중복 이메일, 날짜, 한도)은 서비스가 본다.

MSG_UNKNOWN_FIELD = "고칠 수 없는 항목입니다."
MSG_BAD_APPLICATION_IDS = "신청 번호의 목록을 넣어 주세요."
# 본문의 크기 제한이다. 한 번에 요청할 수 있는 건수(업무 한도)는 서비스가 본다.
MAX_APPLICATION_IDS = 1000


class ApplicationUpdateSerializer(serializers.Serializer):
    """수정의 본문. 온 것만 고친다. 신청한 교육은 바꿀 수 없다."""

    name = serializers.CharField(required=False, max_length=100, validators=[validate_person_name])
    email = serializers.EmailField(
        required=False, max_length=254, validators=[validate_email_is_ascii]
    )
    address = serializers.CharField(required=False, max_length=255)
    contact_date = serializers.DateField(required=False)
    status = serializers.ChoiceField(required=False, choices=Application.Status.choices)
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=500,
        help_text="상태 변경의 메모. 상태가 바뀔 때만 이력에 남는다",
    )

    def validate(self, attrs):
        # 모르는 이름을 조용히 무시하지 않는다. course를 바꾸려는 요청이 성공한 것처럼
        # 보이면 안 된다.
        unknown = set(self.initial_data) - set(self.fields)
        if unknown:
            raise serializers.ValidationError(
                {name: [MSG_UNKNOWN_FIELD] for name in sorted(unknown)}
            )
        return attrs


class NoticeRequestSerializer(serializers.Serializer):
    confirm_resend = serializers.BooleanField(
        required=False, default=False, help_text="이미 보낸 신청에 다시 보내려면 참"
    )


class NoticeStateSerializer(serializers.Serializer):
    """수동 발송을 요청한 뒤의 안내의 값. 화면이 그 행의 "안내" 칸을 바로 고칠 수 있다."""

    notice_state = serializers.ChoiceField(choices=list(selectors.NOTICE_STATE_LABELS))
    notice_label = serializers.CharField(allow_blank=True)


class ApplicationIdsField(serializers.ListField):
    """신청 번호의 목록. 항목의 오류도 다른 400과 같이 문구의 목록 하나로 답한다."""

    child = serializers.IntegerField(min_value=1)

    def run_child_validation(self, data):
        try:
            return super().run_child_validation(data)
        except serializers.ValidationError:
            raise serializers.ValidationError([MSG_BAD_APPLICATION_IDS]) from None


class BulkNoticeRequestSerializer(serializers.Serializer):
    application_ids = ApplicationIdsField(allow_empty=False, max_length=MAX_APPLICATION_IDS)


class BulkNoticeResultSerializer(serializers.Serializer):
    requested = serializers.IntegerField(help_text="요청한 수")
    skipped = serializers.IntegerField(
        help_text="건너뛴 수(미발송이나 실패가 아닌 신청, 없는 번호)"
    )

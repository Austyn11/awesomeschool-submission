"""공개 접수 API의 시리얼라이저.

입력은 일반 Serializer다. ModelSerializer를 쓰면 .save()가 서비스를 우회하고, 고유 제약의
검사가 자동으로 붙어 중복 규칙이 두 곳에 생긴다. 여기는 형식만 본다. 날짜가 내일 이후인지,
동의했는지, 중복인지는 서비스(create_application)가 본다.
"""

from rest_framework import serializers

from applications.models import Application
from applications.validators import validate_email_is_ascii, validate_person_name


def _max_length(field_name: str) -> int:
    """길이는 모델과 같게 둔다."""
    return Application._meta.get_field(field_name).max_length


def _messages(missing: str, **others: str) -> dict[str, str]:
    """신청자가 화면에서 읽는 문구다. 비어 있는 경우(없음, null, 빈 값)는 같은 문구를 쓴다."""
    return {"required": missing, "null": missing, "blank": missing, **others}


class ApplicationCreateSerializer(serializers.Serializer):
    course = serializers.CharField(
        help_text="신청할 교육의 슬러그",
        error_messages=_messages("신청할 교육을 골라 주세요."),
    )
    name = serializers.CharField(
        max_length=_max_length("name"),
        validators=[validate_person_name],
        help_text="이름",
        error_messages=_messages(
            "이름을 입력해 주세요.", max_length="이름은 {max_length}자까지 쓸 수 있습니다."
        ),
    )
    email = serializers.EmailField(
        max_length=_max_length("email"),
        validators=[validate_email_is_ascii],
        help_text="이메일. 같은 교육에 같은 이메일로는 한 번만 신청할 수 있다",
        error_messages=_messages(
            "이메일을 입력해 주세요.",
            invalid="이메일 주소의 형식을 확인해 주세요.",
            max_length="이메일은 {max_length}자까지 쓸 수 있습니다.",
        ),
    )
    address = serializers.CharField(
        max_length=_max_length("address"),
        help_text="주소",
        error_messages=_messages(
            "주소를 입력해 주세요.", max_length="주소는 {max_length}자까지 쓸 수 있습니다."
        ),
    )
    contact_date = serializers.DateField(
        help_text="연락 가능 날짜. 한국 시간으로 내일 이후",
        error_messages=_messages(
            "연락 가능 날짜를 골라 주세요.", invalid="날짜의 형식을 확인해 주세요."
        ),
    )
    consented = serializers.BooleanField(
        required=True,
        help_text="개인정보 수집·이용 동의. 참이어야 접수한다",
        error_messages=_messages(
            "개인정보 수집·이용에 동의해 주세요.", invalid="동의 여부를 확인해 주세요."
        ),
    )


class ApplicationCreatedSerializer(serializers.Serializer):
    """접수의 성공 응답. 신청 번호와 신청자의 개인정보를 돌려주지 않는다.

    공개 API다. 번호는 순서대로 늘어서 접수 건수가 드러난다.
    """

    course = serializers.CharField(help_text="신청한 교육의 슬러그")
    contact_date = serializers.DateField(help_text="접수된 연락 가능 날짜")


class PublicFieldErrorsSerializer(serializers.Serializer):
    """400의 본문(docs/spec.md 7절). API 문서에 쓴다."""

    errors = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        help_text="입력란 이름별 문구 목록. 입력란에 속하지 않는 오류의 이름은 non_field_errors",
    )

"""내보내기 API의 시리얼라이저."""

from rest_framework import serializers


class FieldErrorsSerializer(serializers.Serializer):
    """400의 본문(docs/spec.md 7절). API 문서에 모양을 적는 데만 쓴다."""

    errors = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        help_text="입력란 이름별 문구 목록. 입력란에 속하지 않는 오류의 이름은 non_field_errors다.",
    )


class ErrorSerializer(serializers.Serializer):
    """403, 404의 본문(docs/spec.md 7절). API 문서에 모양을 적는 데만 쓴다."""

    code = serializers.CharField(help_text="오류 코드")
    message = serializers.CharField(help_text="화면에 보여 줄 문구")

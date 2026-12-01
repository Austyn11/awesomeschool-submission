"""오류 응답의 모양을 API 문서에 적는 시리얼라이저(docs/spec.md 7절 "오류 응답").

본문의 모양은 둘뿐이다. 앱마다 따로 두지 않고 여기 것을 쓴다. 실제 응답은 공통 처리
(common.api)가 만든다. 여기는 문서에 적는 데만 쓴다.
"""

from rest_framework import serializers


class FieldErrorsSerializer(serializers.Serializer):
    """400의 본문."""

    errors = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        help_text="입력란 이름별 문구 목록. 입력란에 속하지 않는 오류의 이름은 non_field_errors",
    )


class ErrorSerializer(serializers.Serializer):
    """400이 아닌 오류(403, 404, 409, 429, 500)의 본문."""

    code = serializers.CharField(help_text="오류 코드. 예: not_found, forbidden, throttled")
    message = serializers.CharField(help_text="화면에 보여 줄 문구")

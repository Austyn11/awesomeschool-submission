"""신청 입력의 형식 검사. 공개 접수와 담당자의 수정이 같은 검사를 쓴다.

형식만 본다. 업무 규칙(중복, 날짜의 범위)은 서비스가 본다.
"""

import re
import unicodedata

from rest_framework import serializers

MSG_EMAIL_NOT_ASCII = "영문 이메일 주소를 입력해 주세요."
MSG_NAME_LINE_BREAK = "이름에 줄바꿈은 쓸 수 없습니다."
MSG_NAME_LINK = "이름에 인터넷 주소는 쓸 수 없습니다."

# 제어 문자(Cc)와 줄·문단 구분자(Zl, Zp)
_BREAKING_CATEGORIES = frozenset({"Cc", "Zl", "Zp"})
_LINK = re.compile(r"://|www\.", re.IGNORECASE)


def validate_email_is_ascii(value: str) -> None:
    """영문 이메일 주소만 받는다(docs/spec.md 5절).

    이메일은 소문자로 바꿔 저장하고 DB의 제약이 그것을 확인한다. 영문이 아닌 글자는
    Python과 PostgreSQL의 소문자 변환이 다를 수 있어, 저장할 때 제약에 걸린다.
    """
    if not value.isascii():
        raise serializers.ValidationError(MSG_EMAIL_NOT_ASCII)


def validate_person_name(value: str) -> None:
    """이름은 안내 메일의 본문에 그대로 들어간다. 줄바꿈과 인터넷 주소를 받지 않는다.

    받으면 남의 이메일 주소와 광고 문구를 이름으로 넣어, 기관의 이름으로 메일을 보내게
    할 수 있다.
    """
    if any(unicodedata.category(char) in _BREAKING_CATEGORIES for char in value):
        raise serializers.ValidationError(MSG_NAME_LINE_BREAK)
    if _LINK.search(value):
        raise serializers.ValidationError(MSG_NAME_LINK)

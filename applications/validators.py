"""신청 입력의 형식 검사. 공개 접수와 담당자의 수정이 같은 검사를 쓴다.

형식만 본다. 업무 규칙(중복, 날짜의 범위)은 서비스가 본다.
"""

import re
import unicodedata

from rest_framework import serializers

MSG_EMAIL_NOT_ASCII = "영문 이메일 주소를 입력해 주세요."
MSG_NAME_CHARACTERS = "이름에는 글자와 띄어쓰기, 그리고 - ' · . 만 쓸 수 있습니다."
MSG_NAME_NO_LETTER = "이름을 글자로 적어 주세요."
MSG_NAME_PERIOD = "이름의 마침표 뒤에는 한 칸을 띄워 주세요."

# 이름에 쓰이는 기호. 작은따옴표는 곧은 것과 굽은 것을 함께 받는다.
_NAME_MARKS = frozenset("-'’·")
# 마침표 바로 뒤에 띄어쓰기가 아닌 글자가 붙은 곳
_PERIOD_WITHOUT_SPACE = re.compile(r"\.(?! |$)")


# 글자로 분류되지만 화면에는 빈칸으로 보이는 한글 채움 문자. 받지 않는다.
_INVISIBLE_LETTERS = frozenset("\u115f\u1160\u3164\uffa0")


def _is_letter(char: str) -> bool:
    return unicodedata.category(char)[0] == "L" and char not in _INVISIBLE_LETTERS


def _is_name_character(char: str) -> bool:
    """글자(L), 글자에 붙는 부호(M), 보통의 띄어쓰기, 이름에 쓰이는 기호, 마침표."""
    return (
        _is_letter(char)
        or unicodedata.category(char)[0] == "M"
        or char == " "
        or char in _NAME_MARKS
        or char == "."
    )


def validate_email_is_ascii(value: str) -> None:
    """영문 이메일 주소만 받는다(docs/spec.md 5절).

    이메일은 소문자로 바꿔 저장하고 DB의 제약이 그것을 확인한다. 영문이 아닌 글자는
    Python과 PostgreSQL의 소문자 변환이 다를 수 있어, 저장할 때 제약에 걸린다.
    """
    if not value.isascii():
        raise serializers.ValidationError(MSG_EMAIL_NOT_ASCII)


def validate_person_name(value: str) -> None:
    """이름에 받을 글자를 정해 두고 그 밖은 받지 않는다(docs/spec.md 5절).

    이름은 안내 메일의 본문에 그대로 들어간다. 남의 이메일 주소로 신청하면서 이름에 광고의
    주소나 전화번호를 넣으면 기관의 이름으로 그것이 나간다. 막을 모양을 늘어놓는 방식은
    새는 곳이 생겨서(`evil.com`, `a@b.c`) 받을 것을 정한다.

    받는 것: 글자, 띄어쓰기, 하이픈, 작은따옴표, 가운뎃점, 그리고 뒤가 띄어쓰기이거나 이름의
    끝인 마침표(`Jr.`, `J. R. R.`). 인터넷 주소는 마침표 바로 뒤에 글자가 붙어야 성립한다.
    숫자, `@`, `/`, `:`, 쉼표, 괄호, 전각 띄어쓰기, 줄바꿈과 제어 문자는 받지 않는다. 보이지
    않는 채움 문자도 받지 않고, 읽을 글자가 하나는 있어야 한다.
    """
    if not all(_is_name_character(char) for char in value):
        raise serializers.ValidationError(MSG_NAME_CHARACTERS)
    # 받는 글자만으로 되어 있어도 읽을 글자가 하나는 있어야 한다. 기호나 붙는 부호만으로는
    # 목록과 메일에 빈 이름으로 나온다.
    if not any(_is_letter(char) for char in value):
        raise serializers.ValidationError(MSG_NAME_NO_LETTER)
    if _PERIOD_WITHOUT_SPACE.search(value):
        raise serializers.ValidationError(MSG_NAME_PERIOD)

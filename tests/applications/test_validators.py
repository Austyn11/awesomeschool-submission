"""이름의 형식 검사(docs/spec.md 5절). 받을 것을 정해 두고 그 밖은 받지 않는다."""

import pytest
from rest_framework import serializers

from applications.validators import (
    MSG_NAME_CHARACTERS,
    MSG_NAME_NO_LETTER,
    MSG_NAME_PERIOD,
    validate_person_name,
)


@pytest.mark.parametrize(
    "name",
    [
        "홍길동",
        "김 철수",
        "Mary-Jane O'Neil",
        "Mary-Jane O’Neil",
        "남궁·민수",
        "José Ángel Müller",
        "山田 太郎",
        "Nguyễn Thị Minh",
        # 마침표는 뒤가 띄어쓰기이거나 이름의 끝이면 된다.
        "Martin Luther King Jr.",
        "J. R. R. Tolkien",
        "Mary St. Clair",
        "Sammy Davis Jr. III",
    ],
)
def test_app08_real_names_are_accepted(name):
    validate_person_name(name)


@pytest.mark.parametrize(
    "name",
    [
        # 이메일 주소와 인터넷 주소의 여러 모양
        "scam@evil.example",
        "문의 scam@evil",
        "당첨 http://evil.example",
        "evil.example/event",
        "홍길동 evil:8080",
        # 전화번호를 넣는 길
        "010-1234-5678 로 연락",
        "홍길동2",
        # 그 밖의 기호
        "홍길동!",
        "홍길동 (광고)",
        "홍길동, 당첨",
        "홍_길동",
        "<b>홍길동</b>",
        # 줄바꿈과 제어 문자, 보통의 띄어쓰기가 아닌 공백
        "홍길동\n당첨 안내",
        "홍\r길동",
        "홍 길동",
        "홍\x1b길동",
        "홍\t길동",
        "홍 길동",
    ],
)
def test_app08_names_with_other_characters_are_rejected(name):
    with pytest.raises(serializers.ValidationError) as caught:
        validate_person_name(name)

    assert caught.value.detail == [MSG_NAME_CHARACTERS]


@pytest.mark.parametrize(
    "name", ["evil.example 접속", "J.K. Rowling", "www.evil.example", "홍길동..", "a.b"]
)
def test_app08_period_must_be_followed_by_a_space_or_end_the_name(name):
    # 인터넷 주소는 마침표 바로 뒤에 글자가 붙어야 성립한다.
    with pytest.raises(serializers.ValidationError) as caught:
        validate_person_name(name)

    assert caught.value.detail == [MSG_NAME_PERIOD]


@pytest.mark.parametrize(
    "name",
    [
        # 기호만 있는 이름
        "-",
        "'",
        ".",
        "···",
        "- -",
        # 글자 없이 붙는 부호만 있는 이름
        "\u0301",
    ],
)
def test_app08_name_needs_at_least_one_visible_letter(name):
    # 받는 글자만으로 되어 있어도 읽을 글자가 없으면 이름이 아니다. 목록과 메일에 빈 이름으로 나온다.
    with pytest.raises(serializers.ValidationError) as caught:
        validate_person_name(name)

    assert caught.value.detail == [MSG_NAME_NO_LETTER]


@pytest.mark.parametrize(
    "name",
    [
        "Martin Luther King, Jr.",
        "김민수 (Minsu Kim)",
        "山田\u3000太郎",
        # 보이지 않는 한글 채움 문자. 글자로 분류되지만 화면에는 빈칸이다.
        "홍\u3164길동",
        "\u3164",
        "\u115f\u1160",
        "\uffa0",
    ],
)
def test_app08_comma_parentheses_fullwidth_space_and_fillers_are_rejected(name):
    # 쉼표, 괄호, 전각 띄어쓰기는 받지 않기로 했다. 채움 문자는 글자 사이에 있어도 받지 않는다.
    with pytest.raises(serializers.ValidationError) as caught:
        validate_person_name(name)

    assert caught.value.detail == [MSG_NAME_CHARACTERS]

"""이름의 형식 검사(docs/spec.md 5절). 받을 것을 정해 두고 그 밖은 받지 않는다."""

import pytest
from rest_framework import serializers

from applications.validators import MSG_NAME_CHARACTERS, MSG_NAME_PERIOD, validate_person_name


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

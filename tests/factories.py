"""테스트 데이터를 만드는 공용 함수. 모델이 생길 때마다 함수를 더한다."""

import itertools

from accounts.models import User

_numbers = itertools.count(1)


def next_number() -> int:
    return next(_numbers)


def make_user(
    email: str | None = None,
    password: str = "test-password",
    name: str = "담당자",
    is_active: bool = True,
) -> User:
    email = email or f"staff{next_number()}@example.com"
    return User.objects.create_user(email, password, name=name, is_active=is_active)

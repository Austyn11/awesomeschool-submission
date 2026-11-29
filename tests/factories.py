"""테스트 데이터를 만드는 공용 함수. 모델이 생길 때마다 함수를 더한다."""

import itertools

_numbers = itertools.count(1)


def next_number() -> int:
    return next(_numbers)

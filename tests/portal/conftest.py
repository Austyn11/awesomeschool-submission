"""포털 테스트의 도구."""

import pytest
import time_machine
from django.core.cache import cache

from tests.factories import kst

TODAY = kst(2026, 3, 10, 12, 0)


@pytest.fixture(autouse=True)
def frozen_today():
    """오늘은 2026-03-10(한국 시간 정오)이다. 다른 시각이 필요하면 traveller.move_to를 쓴다."""
    with time_machine.travel(TODAY, tick=False) as traveller:
        yield traveller


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    """요청 수 제한은 캐시에 센다. 앞 테스트가 센 것이 다음 테스트에 남지 않게 한다."""
    cache.clear()
    yield
    cache.clear()

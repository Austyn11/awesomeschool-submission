import pytest
import time_machine

from tests.factories import kst

TODAY = kst(2026, 3, 10, 12, 0)


@pytest.fixture(autouse=True)
def frozen_today():
    """오늘은 2026-03-10(한국 시간 정오)이다. 다른 시각이 필요하면 traveller.move_to를 쓴다."""
    with time_machine.travel(TODAY, tick=False) as traveller:
        yield traveller

import pytest
import time_machine

from tests.factories import kst

RUN_DAY = kst(2026, 3, 10, 12, 0)


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    """샘플 이미지를 실제 업로드 폴더가 아니라 임시 폴더에 쓴다."""
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture(autouse=True)
def run_day():
    """명령을 실행하는 날은 2026-03-10이다. 다른 날이 필요하면 move_to를 쓴다."""
    with time_machine.travel(RUN_DAY, tick=False) as traveller:
        yield traveller

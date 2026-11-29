"""내보내기 테스트의 도구."""

import pytest
import time_machine

from exports import sheets
from tests.factories import kst

TODAY = kst(2026, 3, 10, 12, 0)
SPREADSHEET_ID = "sheet-under-test"


@pytest.fixture(autouse=True)
def frozen_today():
    """오늘은 2026-03-10(한국 시간 정오)이다. 다른 시각이 필요하면 traveller.move_to를 쓴다."""
    with time_machine.travel(TODAY, tick=False) as traveller:
        yield traveller


@pytest.fixture
def sheets_settings(settings):
    """Sheets 설정이 있는 상태."""
    settings.GOOGLE_SHEETS_SPREADSHEET_ID = SPREADSHEET_ID
    settings.GOOGLE_SERVICE_ACCOUNT_FILE = "/nonexistent/key.json"
    return settings


@pytest.fixture
def no_sheets_settings(settings):
    settings.GOOGLE_SHEETS_SPREADSHEET_ID = ""
    settings.GOOGLE_SERVICE_ACCOUNT_FILE = ""
    return settings


@pytest.fixture
def fake_sheets(monkeypatch):
    """실제 클라이언트 자리에 끼운 가짜 클라이언트. Google을 부르지 않는다."""
    client = sheets.FakeSheetsClient()
    monkeypatch.setattr(sheets, "get_client", lambda: client)
    return client


@pytest.fixture(autouse=True)
def no_real_google(monkeypatch):
    """어떤 테스트도 Google에 연결하지 못한다."""

    def refuse(*args, **kwargs):
        raise AssertionError("테스트에서 Google에 연결하려 했습니다.")

    monkeypatch.setattr(sheets, "connect", refuse)

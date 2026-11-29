"""Sheets 클라이언트와 가짜 클라이언트(docs/spec.md 10절 "Google Sheets").

밖에서 쓰는 모양은 replace_tab 하나다. 탭을 받은 행으로 통째로 바꾸고 결과 주소를 돌려준다.
오류는 종류만 담은 SheetsError로 바꿔 낸다. Google이 돌려준 문구는 옮기지 않는다.
"""

from collections.abc import Callable, Iterable

import google.auth.exceptions
import gspread
import requests
from django.conf import settings
from gspread.exceptions import APIError

# Google 호출 하나의 제한 시간(초). 응답이 웹 서버의 요청 제한 시간을 넘지 않게 한다.
TIMEOUT_SECONDS = 6
# 시트에 쓰는 권한만 요청한다. Drive 권한은 필요 없다.
SCOPES = ("https://www.googleapis.com/auth/spreadsheets",)

KIND_NOT_SHARED = "not_shared"
KIND_NOT_FOUND = "not_found"
KIND_TEMPORARY = "temporary"


class SheetsError(Exception):
    """Sheets에 쓰지 못했다. kind는 오류의 종류다."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


class TemporarySheetsError(SheetsError):
    """다시 시도하면 될 수 있는 오류(요청 한도 초과, 서버 쪽의 일시 오류, 시간 초과)."""


def translate_error(exc: Exception) -> SheetsError:
    """라이브러리의 예외를 종류만 담은 예외로 바꾼다."""
    if isinstance(exc, SheetsError):
        return exc
    if isinstance(exc, APIError):
        if exc.code == 403:
            return SheetsError(KIND_NOT_SHARED)
        if exc.code == 404:
            return SheetsError(KIND_NOT_FOUND)
        if exc.code == 429 or 500 <= exc.code < 600:
            return TemporarySheetsError(KIND_TEMPORARY)
    if isinstance(
        exc,
        (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            google.auth.exceptions.TransportError,
        ),
    ):
        return TemporarySheetsError(KIND_TEMPORARY)
    return SheetsError(type(exc).__name__)


def build_replace_request(sheet_id: int, rows: list[list[str]]) -> dict:
    """탭을 rows로 통째로 바꾸는 batchUpdate의 본문.

    지우기와 쓰기가 요청 하나다. 범위를 시트 전체로 주면 값을 주지 않은 칸이 비워진다.
    batchUpdate는 전부 적용되거나 전부 적용되지 않으므로 시트가 비거나 반만 쓰이지 않는다.
    쓰기 전에 시트의 크기를 행에 맞춘다. 시트가 행보다 작으면 쓰기가 거절되기 때문이다.
    값은 문자열(stringValue)로만 쓴다. 수식으로 해석되지 않는다.
    """
    return {
        "requests": [
            {
                "updateSheetProperties": {
                    "properties": {
                        "sheetId": sheet_id,
                        "gridProperties": {
                            "rowCount": max(len(rows), 1),
                            "columnCount": max((len(row) for row in rows), default=1),
                        },
                    },
                    "fields": "gridProperties.rowCount,gridProperties.columnCount",
                }
            },
            {
                "updateCells": {
                    "range": {"sheetId": sheet_id},
                    "rows": [
                        {"values": [{"userEnteredValue": {"stringValue": value}} for value in row]}
                        for row in rows
                    ],
                    "fields": "userEnteredValue",
                }
            },
        ]
    }


def tab_url(spreadsheet_id: str, sheet_id: int) -> str:
    return f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit#gid={sheet_id}"


def connect(credentials_file: str, timeout: float):
    """서비스 계정으로 인증한 gspread의 HTTP 클라이언트. 호출마다 제한 시간이 걸린다."""
    client = gspread.service_account(filename=credentials_file, scopes=SCOPES)
    client.set_timeout(timeout)
    return client.http_client


class SheetsClient:
    """실제 Google Sheets에 쓰는 클라이언트."""

    def __init__(
        self,
        credentials_file: str,
        timeout: float = TIMEOUT_SECONDS,
        connect: Callable | None = None,
    ) -> None:
        self.credentials_file = credentials_file
        self.timeout = timeout
        self._connect = connect

    def replace_tab(self, spreadsheet_id: str, title: str, rows: Iterable[list[str]]) -> str:
        rows = list(rows)
        try:
            http = (self._connect or connect)(self.credentials_file, self.timeout)
            sheet_id = self._find_or_create_tab(http, spreadsheet_id, title)
            http.batch_update(spreadsheet_id, build_replace_request(sheet_id, rows))
        except Exception as exc:  # noqa: BLE001 - 무엇이든 종류만 담은 예외로 바꾼다
            # 원래 예외를 잇지 않는다(from None). 그 문구가 로그로 딸려 가지 않게 한다.
            raise translate_error(exc) from None
        return tab_url(spreadsheet_id, sheet_id)

    @staticmethod
    def _find_or_create_tab(http, spreadsheet_id: str, title: str) -> int:
        metadata = http.fetch_sheet_metadata(spreadsheet_id, params={"fields": "sheets.properties"})
        for sheet in metadata.get("sheets", []):
            if sheet["properties"]["title"] == title:
                return sheet["properties"]["sheetId"]
        # 탭을 만드는 요청은 따로 보낸다. 비는 순간이 없어야 하는 것은 지우기와 쓰기다.
        created = http.batch_update(
            spreadsheet_id, {"requests": [{"addSheet": {"properties": {"title": title}}}]}
        )
        return created["replies"][0]["addSheet"]["properties"]["sheetId"]


class FakeSheetsClient:
    """테스트용 클라이언트. Google을 부르지 않고 받은 호출을 모은다.

    errors에 예외를 넣어 두면 호출마다 앞에서부터 하나씩 던진다. None은 성공이다.
    on_call은 호출 안에서 실행된다. 호출 도중의 상태를 보거나 잠시 멈추는 데 쓴다.
    """

    url = "https://docs.google.com/spreadsheets/d/fake/edit#gid=0"

    def __init__(self, errors: Iterable[Exception | None] = (), on_call: Callable | None = None):
        self.errors = list(errors)
        self.on_call = on_call
        self.calls: list[tuple[str, str, list[list[str]]]] = []

    def replace_tab(self, spreadsheet_id: str, title: str, rows: Iterable[list[str]]) -> str:
        self.calls.append((spreadsheet_id, title, list(rows)))
        if self.on_call:
            self.on_call()
        error = self.errors.pop(0) if self.errors else None
        if error:
            raise error
        return self.url


def get_client() -> SheetsClient:
    """설정으로 만든 클라이언트. 테스트는 이 함수를 바꿔 끼운다."""
    return SheetsClient(settings.GOOGLE_SERVICE_ACCOUNT_FILE, timeout=TIMEOUT_SECONDS)

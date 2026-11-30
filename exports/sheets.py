"""Sheets 클라이언트와 가짜 클라이언트(docs/spec.md 10절 "Google Sheets").

밖에서 쓰는 모양은 replace_tab 하나다. 탭을 받은 행으로 통째로 바꾸고 결과 주소를 돌려준다.
오류는 종류만 담은 SheetsError로 바꿔 낸다. Google이 돌려준 문구는 옮기지 않는다.
"""

import time
from collections.abc import Callable, Iterable

import google.auth.exceptions
import google.auth.transport.requests
import requests
from django.conf import settings
from google.oauth2.service_account import Credentials
from gspread.http_client import HTTPClient

# 내보내기 한 번이 Google에 쓸 수 있는 시간(초). 인증, 탭 찾기, 탭 만들기, 쓰기, 다시 시도를
# 모두 합친 한도다. 웹 서버의 요청 제한 시간(35초)보다 짧게 둔다. 넘으면 담당자는 504를
# 보는데 시트는 바뀌고 기록은 완료가 되기 때문이다.
TOTAL_SECONDS = 25
# 작은 호출(토큰, 탭 찾기, 탭 만들기) 하나의 상한(초). 쓰기에는 남은 시간을 다 준다.
TIMEOUT_SECONDS = 6
# 남은 시간이 이보다 적으면 부르지 않는다. 끝낼 수 없는 호출을 시작하지 않는다.
MIN_CALL_SECONDS = 2
# 제한 시간 가운데 연결에 쓰는 몫의 상한(초). 나머지는 응답을 기다리는 데 쓴다.
CONNECT_SECONDS = 3
# 시트에 쓰는 권한만 요청한다. Drive 권한은 필요 없다.
SCOPES = ("https://www.googleapis.com/auth/spreadsheets",)

KIND_NOT_SHARED = "not_shared"
KIND_NOT_FOUND = "not_found"
KIND_TEMPORARY = "temporary"
# 시간 안에 끝내지 못했다. 우리가 끊은 쓰기가 Google에서는 적용됐을 수 있다.
KIND_TIMEOUT = "timeout"


class SheetsError(Exception):
    """Sheets에 쓰지 못했다. kind는 오류의 종류다."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


class TemporarySheetsError(SheetsError):
    """다시 시도하면 될 수 있는 오류(요청 한도 초과, 서버 쪽의 일시 오류, 시간 초과)."""


class Deadline:
    """내보내기 한 번의 마감 시각. 단조 시계로 재서 시스템 시각이 바뀌어도 흔들리지 않는다."""

    def __init__(
        self, seconds: float = TOTAL_SECONDS, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._clock = clock
        self._ends_at = clock() + seconds

    def remaining(self) -> float:
        return self._ends_at - self._clock()

    def call_timeout(self, cap: float | None = None) -> tuple[float, float]:
        """지금 시작하는 호출의 제한 시간 (연결, 응답). 둘의 합이 남은 시간을 넘지 않는다.

        cap이 있으면 그보다 길지 않다. 남은 시간이 너무 적으면 부르지 말라는 뜻으로 예외다.
        """
        seconds = self.remaining()
        if seconds < MIN_CALL_SECONDS:
            raise TemporarySheetsError(KIND_TIMEOUT)
        if cap is not None:
            seconds = min(seconds, cap)
        connect_seconds = min(CONNECT_SECONDS, seconds / 2)
        return (connect_seconds, seconds - connect_seconds)


def _status_of(exc: Exception) -> int | None:
    """예외에 달린 응답의 HTTP 상태 코드.

    본문이 JSON이 아니면(Google 앞단의 HTML 502 등) 라이브러리는 본문에서 코드를 읽지 못한다.
    그래서 본문의 코드보다 응답의 상태 코드를 먼저 본다.
    """
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(status, int):
        return status
    code = getattr(exc, "code", None)
    return code if isinstance(code, int) and code > 0 else None


def translate_error(exc: Exception) -> SheetsError:
    """라이브러리의 예외를 종류만 담은 예외로 바꾼다."""
    if isinstance(exc, SheetsError):
        return exc
    # 연결 시간 초과는 연결 오류이기도 하다. 시간 초과를 먼저 본다.
    if isinstance(exc, requests.exceptions.Timeout):
        return TemporarySheetsError(KIND_TIMEOUT)
    status = _status_of(exc)
    if status == 403:
        return SheetsError(KIND_NOT_SHARED)
    if status == 404:
        return SheetsError(KIND_NOT_FOUND)
    if status is not None and (status == 429 or 500 <= status < 600):
        return TemporarySheetsError(KIND_TEMPORARY)
    if isinstance(
        exc,
        (requests.exceptions.ConnectionError, google.auth.exceptions.TransportError),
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


class DeadlineAuthRequest:
    """토큰을 받는 요청에 마감을 건다.

    google-auth는 이 요청에 120초를 넘기거나 제한 시간을 넘기지 않고, 일시 오류면 안에서
    세 번까지 다시 부른다. 부를 때마다 제한 시간을 남은 시간에 맞추고, 남은 시간이 없으면
    부르지 않는다. 그래서 안쪽의 재시도도 전체 마감을 넘지 못한다.
    """

    def __init__(self, inner: Callable, deadline: Deadline) -> None:
        self.inner = inner
        self.deadline = deadline

    def __call__(self, url, method="GET", body=None, headers=None, timeout=None, **kwargs):
        timeout = self.deadline.call_timeout(cap=TIMEOUT_SECONDS)
        return self.inner(url, method=method, body=body, headers=headers, timeout=timeout, **kwargs)


def build_session(credentials, deadline: Deadline):
    """Sheets를 부르는 세션. 라이브러리가 스스로 다시 시도하는 길을 모두 막는다.

    - 토큰 요청: google-auth의 기본 세션은 연결 오류에 세 번 다시 시도한다. 다시 시도하지
      않는 세션을 따로 준다.
    - 401: 기본은 토큰을 다시 받아 같은 요청을 두 번 더 보낸다. 토큰은 방금 받은 것이므로
      하지 않는다.
    다시 시도는 services.export_to_sheets가 남은 시간을 보고 한 번만 한다.
    """
    return google.auth.transport.requests.AuthorizedSession(
        credentials, max_refresh_attempts=0, auth_request=_token_request(deadline)
    )


def _token_request(deadline: Deadline) -> DeadlineAuthRequest:
    return DeadlineAuthRequest(google.auth.transport.requests.Request(requests.Session()), deadline)


def connect(credentials_file: str, deadline: Deadline):
    """서비스 계정으로 인증한 gspread의 HTTP 클라이언트. 토큰을 여기서 한 번 받는다."""
    credentials = Credentials.from_service_account_file(credentials_file, scopes=SCOPES)
    credentials.refresh(_token_request(deadline))
    return HTTPClient(auth=None, session=build_session(credentials, deadline))


class SheetsClient:
    """실제 Google Sheets에 쓰는 클라이언트.

    내보내기 한 번에 하나를 만든다. 연결과 인증은 한 번만 하고, 다시 시도할 때 이어서 쓴다.
    """

    def __init__(self, credentials_file: str, connect: Callable | None = None) -> None:
        self.credentials_file = credentials_file
        self._connect = connect
        self._http = None

    def replace_tab(
        self,
        spreadsheet_id: str,
        title: str,
        rows: Iterable[list[str]],
        deadline: Deadline | None = None,
    ) -> str:
        rows = list(rows)
        deadline = deadline or Deadline()
        try:
            if self._http is None:
                self._http = (self._connect or connect)(self.credentials_file, deadline)
            http = self._http
            sheet_id = self._find_or_create_tab(http, spreadsheet_id, title, deadline)
            # 쓰기가 가장 큰 호출이다. 남은 시간을 다 준다.
            http.set_timeout(deadline.call_timeout())
            http.batch_update(spreadsheet_id, build_replace_request(sheet_id, rows))
        except Exception as exc:  # noqa: BLE001 - 무엇이든 종류만 담은 예외로 바꾼다
            # 원래 예외를 잇지 않는다(from None). 그 문구가 로그로 딸려 가지 않게 한다.
            raise translate_error(exc) from None
        return tab_url(spreadsheet_id, sheet_id)

    @staticmethod
    def _find_or_create_tab(http, spreadsheet_id: str, title: str, deadline: Deadline) -> int:
        http.set_timeout(deadline.call_timeout(cap=TIMEOUT_SECONDS))
        metadata = http.fetch_sheet_metadata(spreadsheet_id, params={"fields": "sheets.properties"})
        for sheet in metadata.get("sheets", []):
            if sheet["properties"]["title"] == title:
                return sheet["properties"]["sheetId"]
        # 탭을 만드는 요청은 따로 보낸다. 비는 순간이 없어야 하는 것은 지우기와 쓰기다.
        http.set_timeout(deadline.call_timeout(cap=TIMEOUT_SECONDS))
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
        self.deadlines: list[Deadline | None] = []

    def replace_tab(
        self,
        spreadsheet_id: str,
        title: str,
        rows: Iterable[list[str]],
        deadline: Deadline | None = None,
    ) -> str:
        self.calls.append((spreadsheet_id, title, list(rows)))
        self.deadlines.append(deadline)
        if self.on_call:
            self.on_call()
        error = self.errors.pop(0) if self.errors else None
        if error:
            raise error
        return self.url


def get_client() -> SheetsClient:
    """설정으로 만든 클라이언트. 테스트는 이 함수를 바꿔 끼운다."""
    return SheetsClient(settings.GOOGLE_SERVICE_ACCOUNT_FILE)

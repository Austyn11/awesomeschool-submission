import google.auth.exceptions
import pytest
import requests
from gspread.exceptions import APIError

from exports import sheets


class StubResponse:
    def __init__(self, status):
        self.status_code = status
        self.text = ""

    def json(self):
        return {
            "error": {"code": self.status_code, "message": "신청자 이름이 든 문구", "status": "X"}
        }


class StubHttp:
    """gspread의 HTTP 클라이언트 자리. 받은 호출을 모은다."""

    def __init__(self, tabs=(), fail_on=None):
        self.tabs = dict(tabs)
        self.fail_on = fail_on or {}
        self.calls = []

    def _maybe_fail(self, name):
        error = self.fail_on.get(name)
        if error:
            raise error

    def fetch_sheet_metadata(self, spreadsheet_id, params=None):
        self.calls.append(("get", spreadsheet_id, params))
        self._maybe_fail("get")
        return {
            "sheets": [
                {"properties": {"title": title, "sheetId": sheet_id}}
                for title, sheet_id in self.tabs.items()
            ]
        }

    def batch_update(self, spreadsheet_id, body):
        self.calls.append(("batch", spreadsheet_id, body))
        self._maybe_fail("batch")
        replies = []
        for request in body["requests"]:
            if "addSheet" in request:
                replies.append({"addSheet": {"properties": {"sheetId": 77}}})
            else:
                replies.append({})
        return {"replies": replies}


def client_with(http):
    return sheets.SheetsClient("/key.json", connect=lambda path, timeout: http)


ROWS = [["신청 번호", "이름"], ["1", "홍길동"], ["2", "'=1+1"]]


def test_replace_request_clears_and_writes_in_one_request():
    body = sheets.build_replace_request(5, ROWS)

    updates = [r["updateCells"] for r in body["requests"] if "updateCells" in r]
    assert len(updates) == 1
    # 범위에 시트만 적으면 시트 전체다. 값을 주지 않은 칸은 비워진다.
    assert updates[0]["range"] == {"sheetId": 5}
    assert updates[0]["fields"] == "userEnteredValue"
    assert len(updates[0]["rows"]) == 3
    # 지우는 요청을 따로 두지 않는다.
    kinds = [next(iter(r)) for r in body["requests"]]
    assert kinds == ["updateSheetProperties", "updateCells"]


def test_replace_request_fits_grid_to_rows():
    body = sheets.build_replace_request(5, ROWS)

    resize = body["requests"][0]["updateSheetProperties"]
    assert resize["properties"] == {
        "sheetId": 5,
        "gridProperties": {"rowCount": 3, "columnCount": 2},
    }
    assert resize["fields"] == "gridProperties.rowCount,gridProperties.columnCount"


def test_replace_request_writes_values_as_strings():
    body = sheets.build_replace_request(5, ROWS)

    cells = [cell for row in body["requests"][1]["updateCells"]["rows"] for cell in row["values"]]
    assert len(cells) == 6
    assert all(list(cell) == ["userEnteredValue"] for cell in cells)
    assert all(list(cell["userEnteredValue"]) == ["stringValue"] for cell in cells)
    assert cells[5]["userEnteredValue"]["stringValue"] == "'=1+1"


@pytest.mark.parametrize(
    ("status", "kind", "temporary"),
    [
        (403, "not_shared", False),
        (404, "not_found", False),
        (429, "temporary", True),
        (500, "temporary", True),
        (503, "temporary", True),
        (400, "APIError", False),
    ],
)
def test_api_error_status_maps_to_kind(status, kind, temporary):
    error = sheets.translate_error(APIError(StubResponse(status)))

    assert error.kind == kind
    assert isinstance(error, sheets.TemporarySheetsError) is temporary
    # 종류만 남긴다. Google이 돌려준 문구를 옮기지 않는다.
    assert str(error) == kind


@pytest.mark.parametrize(
    ("raised", "kind", "temporary"),
    [
        (requests.exceptions.ReadTimeout("x"), "temporary", True),
        (requests.exceptions.ConnectionError("x"), "temporary", True),
        (google.auth.exceptions.TransportError("x"), "temporary", True),
        (google.auth.exceptions.RefreshError("x"), "RefreshError", False),
        (FileNotFoundError("/key.json"), "FileNotFoundError", False),
    ],
)
def test_other_errors_map_to_kind(raised, kind, temporary):
    error = sheets.translate_error(raised)

    assert error.kind == kind
    assert isinstance(error, sheets.TemporarySheetsError) is temporary


def test_client_replaces_existing_tab_with_one_write():
    http = StubHttp(tabs={"신청목록": 5})

    url = client_with(http).replace_tab("sheet-1", "신청목록", ROWS)

    assert [call[0] for call in http.calls] == ["get", "batch"]
    assert http.calls[1][2] == sheets.build_replace_request(5, ROWS)
    assert url == "https://docs.google.com/spreadsheets/d/sheet-1/edit#gid=5"


def test_client_creates_missing_tab_before_writing():
    http = StubHttp(tabs={"다른 탭": 1})

    url = client_with(http).replace_tab("sheet-1", "신청목록", ROWS)

    assert [call[0] for call in http.calls] == ["get", "batch", "batch"]
    assert http.calls[1][2] == {"requests": [{"addSheet": {"properties": {"title": "신청목록"}}}]}
    assert http.calls[2][2] == sheets.build_replace_request(77, ROWS)
    assert url.endswith("#gid=77")


def test_client_turns_library_errors_into_sheets_errors():
    http = StubHttp(tabs={"신청목록": 5}, fail_on={"batch": APIError(StubResponse(403))})

    with pytest.raises(sheets.SheetsError) as caught:
        client_with(http).replace_tab("sheet-1", "신청목록", ROWS)

    assert caught.value.kind == "not_shared"


def test_client_passes_timeout_when_connecting():
    seen = []

    def connect(path, timeout):
        seen.append((path, timeout))
        return StubHttp(tabs={"신청목록": 5})

    sheets.SheetsClient("/key.json", connect=connect).replace_tab("s", "신청목록", ROWS)

    assert seen == [("/key.json", 6)]


def test_get_client_uses_settings(sheets_settings):
    client = sheets.get_client()

    assert isinstance(client, sheets.SheetsClient)
    assert client.credentials_file == "/nonexistent/key.json"
    assert client.timeout == 6


def test_fake_client_records_calls():
    fake = sheets.FakeSheetsClient(errors=[sheets.TemporarySheetsError("temporary")])

    with pytest.raises(sheets.TemporarySheetsError):
        fake.replace_tab("sheet-1", "신청목록", ROWS)
    url = fake.replace_tab("sheet-1", "신청목록", iter(ROWS))

    assert fake.calls == [("sheet-1", "신청목록", ROWS), ("sheet-1", "신청목록", ROWS)]
    assert url == fake.url

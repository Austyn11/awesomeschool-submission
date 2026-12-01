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


class HtmlResponse(StubResponse):
    """Google 앞단이 JSON이 아닌 본문으로 답한 경우."""

    def json(self):
        raise ValueError("Expecting value")


class Clock:
    """테스트가 움직이는 단조 시계."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def deadline_with(clock, seconds=25):
    return sheets.Deadline(seconds, clock=clock)


class StubHttp:
    """gspread의 HTTP 클라이언트 자리. 받은 호출을 모은다."""

    def __init__(self, tabs=(), fail_on=None, clock=None, takes=0):
        self.tabs = dict(tabs)
        self.fail_on = fail_on or {}
        self.calls = []
        self.timeout = None
        self.timeouts = []
        self.clock = clock
        self.takes = takes

    def set_timeout(self, timeout):
        self.timeout = timeout

    def _spend(self, name):
        self.timeouts.append((name, self.timeout))
        if self.clock:
            self.clock.now += self.takes

    def _maybe_fail(self, name):
        error = self.fail_on.get(name)
        if error:
            raise error

    def fetch_sheet_metadata(self, spreadsheet_id, params=None):
        self.calls.append(("get", spreadsheet_id, params))
        self._spend("get")
        self._maybe_fail("get")
        return {
            "sheets": [
                {"properties": {"title": title, "sheetId": sheet_id}}
                for title, sheet_id in self.tabs.items()
            ]
        }

    def batch_update(self, spreadsheet_id, body):
        self.calls.append(("batch", spreadsheet_id, body))
        self._spend("batch")
        self._maybe_fail("batch")
        replies = []
        for request in body["requests"]:
            if "addSheet" in request:
                replies.append({"addSheet": {"properties": {"sheetId": 77}}})
            else:
                replies.append({})
        return {"replies": replies}


def client_with(http):
    return sheets.SheetsClient("/key.json", connect=lambda path, deadline: http)


ROWS = [["신청 번호", "이름"], ["1", "홍길동"], ["2", "=1+1"]]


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


def test_export02_replace_request_writes_values_as_strings():
    body = sheets.build_replace_request(5, ROWS)

    cells = [cell for row in body["requests"][1]["updateCells"]["rows"] for cell in row["values"]]
    assert len(cells) == 6
    assert all(list(cell) == ["userEnteredValue"] for cell in cells)
    assert all(list(cell["userEnteredValue"]) == ["stringValue"] for cell in cells)
    # 수식처럼 생긴 값도 문자열 값이다. formulaValue로 쓰지 않으므로 실행되지 않는다.
    assert cells[5]["userEnteredValue"] == {"stringValue": "=1+1"}
    assert "formulaValue" not in str(body)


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
    ("status", "kind", "temporary"),
    [
        (502, "temporary", True),
        (503, "temporary", True),
        (429, "temporary", True),
        (403, "not_shared", False),
        (400, "APIError", False),
    ],
)
def test_non_json_error_response_is_classified_by_status(status, kind, temporary):
    # 본문을 읽지 못하면 gspread는 코드를 -1로 둔다. 응답의 상태 코드를 본다.
    raised = APIError(HtmlResponse(status))
    assert raised.code == -1

    error = sheets.translate_error(raised)

    assert error.kind == kind
    assert isinstance(error, sheets.TemporarySheetsError) is temporary


def test_error_carrying_response_is_classified_by_status():
    raised = requests.exceptions.JSONDecodeError("Expecting value", "<html>", 0)
    raised.response = HtmlResponse(502)

    error = sheets.translate_error(raised)

    assert isinstance(error, sheets.TemporarySheetsError)


@pytest.mark.parametrize(
    ("raised", "kind", "temporary"),
    [
        (requests.exceptions.ReadTimeout("x"), "timeout", True),
        (requests.exceptions.ConnectTimeout("x"), "timeout", True),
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


def test_deadline_gives_each_call_no_more_than_what_is_left():
    clock = Clock()
    deadline = deadline_with(clock, 25)

    assert deadline.remaining() == 25
    assert sum(deadline.call_timeout(cap=6)) == 6
    assert sum(deadline.call_timeout()) == 25
    clock.now += 21
    assert sum(deadline.call_timeout(cap=6)) == 4
    assert sum(deadline.call_timeout()) == 4


def test_deadline_refuses_call_with_under_two_seconds_left():
    clock = Clock()
    deadline = deadline_with(clock, 25)
    clock.now += 23.5

    with pytest.raises(sheets.TemporarySheetsError) as caught:
        deadline.call_timeout(cap=6)

    assert caught.value.kind == "timeout"


def test_client_gives_small_calls_the_cap_and_the_write_all_that_is_left():
    clock = Clock()
    http = StubHttp(tabs={"다른 탭": 1}, clock=clock, takes=4)

    client_with(http).replace_tab("s", "신청목록", ROWS, deadline=deadline_with(clock, 25))

    names = [name for name, _ in http.timeouts]
    totals = [sum(timeout) for _, timeout in http.timeouts]
    assert names == ["get", "batch", "batch"]
    # 탭 찾기와 탭 만들기는 6초까지, 쓰기는 남은 시간 전부(25 - 4 - 4)다.
    assert totals == [6, 6, 17]


def test_client_call_timeouts_never_exceed_remaining_time():
    clock = Clock()
    http = StubHttp(tabs={"신청목록": 5}, clock=clock, takes=0)
    deadline = deadline_with(clock, 25)
    clock.now += 21

    client_with(http).replace_tab("s", "신청목록", ROWS, deadline=deadline)

    assert [sum(timeout) for _, timeout in http.timeouts] == [4, 4]


def test_client_does_not_write_when_time_ran_out_before_the_write():
    clock = Clock()
    http = StubHttp(tabs={"신청목록": 5}, clock=clock, takes=24)

    with pytest.raises(sheets.TemporarySheetsError) as caught:
        client_with(http).replace_tab("s", "신청목록", ROWS, deadline=deadline_with(clock, 25))

    assert caught.value.kind == "timeout"
    assert [call[0] for call in http.calls] == ["get"]


def test_client_connects_once_and_reuses_it_on_second_attempt():
    clock = Clock()
    http = StubHttp(tabs={"신청목록": 5}, fail_on={"batch": APIError(StubResponse(503))})
    seen = []

    def connect(path, deadline):
        seen.append((path, deadline))
        return http

    client = sheets.SheetsClient("/key.json", connect=connect)
    deadline = deadline_with(clock)
    with pytest.raises(sheets.TemporarySheetsError):
        client.replace_tab("s", "신청목록", ROWS, deadline=deadline)
    http.fail_on = {}
    client.replace_tab("s", "신청목록", ROWS, deadline=deadline)

    assert seen == [("/key.json", deadline)]


def test_client_without_deadline_gets_the_default_total():
    http = StubHttp(tabs={"신청목록": 5})

    client_with(http).replace_tab("s", "신청목록", ROWS)

    assert [round(sum(timeout)) for _, timeout in http.timeouts] == [6, 25]


class StubAuthRequest:
    def __init__(self):
        self.calls = []

    def __call__(self, url, method="GET", body=None, headers=None, timeout=None, **kwargs):
        self.calls.append({"url": url, "method": method, "timeout": timeout})
        return "response"


def test_token_request_timeout_follows_deadline_not_caller():
    clock = Clock()
    inner = StubAuthRequest()
    request = sheets.DeadlineAuthRequest(inner, deadline_with(clock, 25))

    # google-auth는 제한 시간을 120초로 넘기거나 아예 넘기지 않는다. 어느 쪽이든 마감을 따른다.
    assert request("https://oauth2.example/token", method="POST", timeout=120) == "response"
    clock.now += 22
    request("https://oauth2.example/token", method="POST")

    assert [sum(call["timeout"]) for call in inner.calls] == [6, 3]


def test_token_request_is_refused_when_time_ran_out():
    clock = Clock()
    inner = StubAuthRequest()
    request = sheets.DeadlineAuthRequest(inner, deadline_with(clock, 25))
    clock.now += 24

    # google-auth가 안에서 다시 시도해도 마감을 넘겨 부르지 못한다.
    with pytest.raises(sheets.TemporarySheetsError):
        request("https://oauth2.example/token", method="POST")

    assert inner.calls == []


def test_session_does_not_retry_or_refresh_on_its_own():
    clock = Clock()
    session = sheets.build_session(object(), deadline_with(clock))

    # 401에 토큰을 다시 받아 같은 요청을 되풀이하지 않는다.
    assert session._max_refresh_attempts == 0
    assert isinstance(session._auth_request, sheets.DeadlineAuthRequest)
    # 토큰 요청과 Sheets 요청 모두 연결 오류에 따로 다시 시도하지 않는다.
    assert session.get_adapter("https://sheets.googleapis.com/").max_retries.total == 0
    token_session = session._auth_request.inner.session
    assert token_session.get_adapter("https://oauth2.googleapis.com/").max_retries.total == 0


def test_get_client_uses_settings(sheets_settings):
    client = sheets.get_client()

    assert isinstance(client, sheets.SheetsClient)
    assert client.credentials_file == "/nonexistent/key.json"


def test_fake_client_records_deadline():
    fake = sheets.FakeSheetsClient()
    deadline = sheets.Deadline()

    fake.replace_tab("sheet-1", "신청목록", ROWS, deadline=deadline)

    assert fake.deadlines == [deadline]


def test_fake_client_records_calls():
    fake = sheets.FakeSheetsClient(errors=[sheets.TemporarySheetsError("temporary")])

    with pytest.raises(sheets.TemporarySheetsError):
        fake.replace_tab("sheet-1", "신청목록", ROWS)
    url = fake.replace_tab("sheet-1", "신청목록", iter(ROWS))

    assert fake.calls == [("sheet-1", "신청목록", ROWS), ("sheet-1", "신청목록", ROWS)]
    assert url == fake.url


# --- 실제 라이브러리를 끼운 확인. 전송만 가짜다. Google에 연결하지 않는다. ---

real_connect = sheets.connect


@pytest.fixture
def key_file(monkeypatch):
    """키 파일을 읽는 자리에 테스트 안에서 만든 서명 키를 끼운다. 키 파일은 어디에도 없다."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from google.auth import crypt
    from google.oauth2.service_account import Credentials

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    loaded = []

    def from_file(filename, scopes=None):
        loaded.append((filename, tuple(scopes)))
        return Credentials(
            crypt.RSASigner.from_string(pem),
            "exporter@example.iam.gserviceaccount.com",
            "https://oauth2.example/token",
            scopes=scopes,
        )

    monkeypatch.setattr(Credentials, "from_service_account_file", from_file)
    return "/run/secrets/key.json", loaded


@pytest.fixture
def wire(monkeypatch):
    """requests의 전송을 가로챈다. 보낸 요청의 주소와 제한 시간을 모으고 정해 둔 답을 준다."""
    import json

    sent = []
    answers = {}

    def send(adapter, request, timeout=None, **kwargs):
        sent.append((request.method, request.url, timeout))
        status, body = next(
            (answer for part, answer in answers.items() if part in request.url),
            (500, "<html>no answer</html>"),
        )
        if callable(status):
            status, body = status()
        response = requests.Response()
        response.status_code = status
        response.request = request
        response.url = request.url
        response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    answers["oauth2.example/token"] = (200, {"access_token": "t", "expires_in": 3600})
    return sent, answers


def total(timeout):
    return (
        timeout.connect_timeout + timeout.read_timeout
        if hasattr(timeout, "read_timeout")
        else sum(timeout)
    )


def test_real_client_fetches_token_once_and_bounds_every_call(key_file, wire):
    sent, answers = wire
    clock = Clock()
    answers[":batchUpdate"] = (503, "<html>Service Unavailable</html>")
    answers["/spreadsheets/sheet-1"] = (
        200,
        {"sheets": [{"properties": {"title": "신청목록", "sheetId": 5}}]},
    )
    path, loaded = key_file
    client = sheets.SheetsClient(path, connect=real_connect)
    deadline = deadline_with(clock, 25)

    # 첫 시도: 쓰기가 JSON이 아닌 503으로 끝난다. 일시 오류다.
    with pytest.raises(sheets.TemporarySheetsError) as caught:
        client.replace_tab("sheet-1", "신청목록", ROWS, deadline=deadline)
    assert caught.value.kind == "temporary"

    clock.now += 12
    answers[":batchUpdate"] = (200, {"replies": [{}, {}]})
    url = client.replace_tab("sheet-1", "신청목록", ROWS, deadline=deadline)

    assert url.endswith("#gid=5")
    kinds = [
        "token" if "token" in u else "write" if "batchUpdate" in u else "find" for _, u, _ in sent
    ]
    # 토큰은 한 번만 받고 두 번째 시도가 다시 쓴다.
    assert kinds == ["token", "find", "write", "find", "write"]
    assert [total(timeout) for _, _, timeout in sent] == [6, 6, 25, 6, 13]
    # 키 파일은 한 번 읽고, 시트에 쓰는 권한만 요청한다.
    assert loaded == [(path, ("https://www.googleapis.com/auth/spreadsheets",))]


def test_real_client_does_not_repeat_request_on_401(key_file, wire):
    sent, answers = wire
    answers["/spreadsheets/sheet-1"] = (
        401,
        {"error": {"code": 401, "message": "x", "status": "U"}},
    )

    with pytest.raises(sheets.SheetsError) as caught:
        sheets.SheetsClient(key_file[0], connect=real_connect).replace_tab(
            "sheet-1", "신청목록", ROWS
        )

    assert caught.value.kind == "APIError"
    assert len(sent) == 2  # 토큰 한 번, 요청 한 번


def test_real_client_stops_token_retries_at_deadline(key_file, wire, monkeypatch):
    sent, answers = wire
    clock = Clock()

    def slow_failure():
        clock.now += 12
        return 503, {"error": "internal_failure"}

    answers["oauth2.example/token"] = (slow_failure, None)
    # google-auth가 다시 시도하기 전에 쉬는 시간은 기다리지 않는다.
    monkeypatch.setattr("google.auth._exponential_backoff.time.sleep", lambda seconds: None)

    with pytest.raises(sheets.TemporarySheetsError) as caught:
        sheets.SheetsClient(key_file[0], connect=real_connect).replace_tab(
            "sheet-1", "신청목록", ROWS, deadline=deadline_with(clock, 25)
        )

    # 세 번까지 다시 부르는 라이브러리가 두 번에서 멈춘다. 세 번째는 남은 시간이 1초다.
    assert caught.value.kind == "timeout"
    assert len(sent) == 2

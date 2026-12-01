import csv
import io
from datetime import date

import pytest
from django.db import OperationalError
from django.http import StreamingHttpResponse

from applications import selectors
from exports import api, services
from exports.csv import stream_csv
from tests.factories import make_application, make_course

pytestmark = pytest.mark.django_db

URL = "/api/v1/manage/applications/export.csv"


def download(client, **params):
    response = client.get(URL, params)
    assert response.status_code == 200, response
    text = b"".join(response.streaming_content).decode("utf-8")
    return response, text


def parse(text):
    """BOM과 머리 행을 뺀 행들."""
    rows = list(csv.reader(io.StringIO(text.removeprefix("﻿"))))
    assert tuple(rows[0]) == services.COLUMNS
    return rows[1:]


def test_export01_csv_has_all_filtered_rows_not_one_page(staff_client):
    course = make_course(slug="python")
    wanted = {str(make_application(course=course).pk) for _ in range(30)}
    make_application(course=make_course(slug="other"))

    _, text = download(staff_client, course="python", page="2")

    assert {row[0] for row in parse(text)} == wanted


def test_export01_csv_follows_list_filters_search_and_ordering(staff_client):
    course = make_course(slug="python")
    late = make_application(course=course, name="김하나", contact_date=date(2026, 3, 5))
    early = make_application(course=course, name="김둘", contact_date=date(2026, 3, 2))
    # 검색어, 안내 조건, 상태, 날짜, 교육에서 하나씩 벗어나는 신청들
    make_application(course=course, name="박셋", contact_date=date(2026, 3, 3))
    make_application(course=course, name="김넷", contact_date=date(2026, 3, 20))
    make_application(
        course=course, name="김다섯", contact_date=date(2026, 3, 4), status="completed"
    )
    make_application(course=course, name="김여섯", contact_date=date(2026, 2, 1))
    make_application(name="김일곱", contact_date=date(2026, 3, 4))

    _, text = download(
        staff_client,
        course="python",
        # 완료되지 않은 채 날짜가 지난 신청은 종료다(APP-10). 상태의 조건은 보이는 상태다.
        status="closed",
        contact_date_from="2026-03-01",
        contact_date_to="2026-03-31",
        q="김",
        mail="missed",
        ordering="contact_date",
    )

    assert [row[0] for row in parse(text)] == [str(early.pk), str(late.pk)]
    assert parse(text)[0][6:8] == ["종료", "미발송"]


def test_export02_csv_guards_formula_values(staff_client):
    make_application(name="=1+1", address="@SUM(A1)")

    _, text = download(staff_client)

    (row,) = parse(text)
    assert row[2] == "'=1+1"
    assert row[4] == "'@SUM(A1)"


def test_csv_quotes_commas_and_newlines(staff_client):
    make_application(name='홍 "길동"', address="서울시, 중구\n1층")

    _, text = download(staff_client)

    assert '"홍 ""길동"""' in text
    assert '"서울시, 중구\n1층"' in text
    (row,) = parse(text)
    assert row[2] == '홍 "길동"'
    assert row[4] == "서울시, 중구\n1층"


def test_csv_starts_with_bom_and_header(staff_client):
    make_application()

    raw = b"".join(staff_client.get(URL).streaming_content)

    assert raw.startswith(b"\xef\xbb\xbf")
    first_line = raw.decode("utf-8").removeprefix("﻿").split("\r\n")[0]
    assert first_line == ",".join(services.COLUMNS)


def test_csv_is_streamed_as_attachment(staff_client):
    response = staff_client.get(URL)

    assert isinstance(response, StreamingHttpResponse)
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    assert response["Content-Disposition"] == 'attachment; filename="applications-20260310.csv"'


def test_csv_reads_rows_lazily():
    make_application()
    make_application()
    stream = stream_csv(selectors.list_applications())

    assert next(stream).startswith("﻿")
    assert len(list(stream)) == 2


class BrokenQuerySet:
    """첫 쿼리에서 실패하는 쿼리셋."""

    def iterator(self, chunk_size=None):
        raise OperationalError("connection lost")
        yield


def test_csv_runs_first_query_before_any_output():
    # 흘려보내기 전에 실패해야 응답의 상태 코드를 정할 수 있다.
    with pytest.raises(OperationalError):
        stream_csv(BrokenQuerySet())


def test_csv_first_query_failure_is_error_response_not_empty_200(staff_client, monkeypatch):
    monkeypatch.setattr(api, "list_applications", lambda filters: BrokenQuerySet())
    staff_client.raise_request_exception = False

    response = staff_client.get(URL)

    assert response.status_code == 500
    assert "attachment" not in response.get("Content-Disposition", "")


def test_csv_with_no_rows_is_header_only(staff_client):
    _, text = download(staff_client)

    assert parse(text) == []


@pytest.mark.parametrize("param", ["q", "course"])
def test_csv_with_nul_in_filter_is_400(staff_client, param):
    response = staff_client.get(URL, {param: "a\x00b"})

    assert response.status_code == 400
    assert list(response.json()["errors"]) == [param]


@pytest.mark.parametrize(
    ("param", "value"),
    [("ordering", "name"), ("mail", "sent"), ("status", "x"), ("contact_date_from", "어제")],
)
def test_csv_with_bad_filter_is_400_before_streaming(staff_client, param, value):
    response = staff_client.get(URL, {param: value})

    assert response.status_code == 400
    assert list(response.json()["errors"]) == [param]


def test_csv_requires_staff(client):
    response = client.get(URL)

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"

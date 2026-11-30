"""내보내기 조각. 관리자 화면이 값 없이 끼우므로 request만 있는 문맥으로 그려 본다."""

import html
import re
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string

from exports.templatetags import exports_panel


def render(rf, **params):
    return render_to_string("exports/_panel.html", {"request": rf.get("/manage/", params)})


def tag(page, marker):
    """marker 속성이 붙은 태그 하나의 여는 태그."""
    (found,) = re.findall(rf"<[^>]*\s{marker}(?=[\s>])[^>]*>", page)
    return found


def attribute(opening_tag, name):
    match = re.search(rf'\b{name}="([^"]*)"', opening_tag)
    return html.unescape(match.group(1)) if match else None


def test_export05_panel_disables_sheets_button_without_settings(rf, no_sheets_settings):
    page = render(rf)

    assert " disabled" in tag(page, "data-export-submit")
    assert "Google Sheets 연동이 설정되지 않았습니다" in page
    # CSV는 설정과 상관없이 쓸 수 있다.
    assert attribute(tag(page, "data-export-csv"), "href")


def test_panel_enables_sheets_button_with_settings(rf, sheets_settings):
    page = render(rf)

    assert " disabled" not in tag(page, "data-export-submit")
    assert "설정되지 않았습니다" not in page
    assert attribute(tag(page, "data-export-form"), "data-url") == "/api/v1/exports/"


def test_panel_csv_link_keeps_current_filters_without_page(rf):
    page = render(
        rf,
        course="python",
        status="received",
        q="홍 길동&x=1",
        mail="missed",
        ordering="contact_date",
        contact_date_from="2026-03-01",
        page="3",
    )

    url = urlsplit(attribute(tag(page, "data-export-csv"), "href"))
    assert url.path == "/api/v1/manage/applications/export.csv"
    assert parse_qs(url.query) == {
        "course": ["python"],
        "status": ["received"],
        "q": ["홍 길동&x=1"],
        "mail": ["missed"],
        "ordering": ["contact_date"],
        "contact_date_from": ["2026-03-01"],
    }


def test_panel_csv_link_without_filters_has_no_query(rf):
    page = render(rf, page="2")

    assert attribute(tag(page, "data-export-csv"), "href") == (
        "/api/v1/manage/applications/export.csv"
    )


def test_panel_defaults_start_date_to_three_months_ago(rf):
    page = render(rf)

    assert attribute(tag(page, 'name="contact_date_from"'), "value") == "2025-12-10"
    assert attribute(tag(page, 'name="contact_date_to"'), "value") == ""
    starts = re.findall(r'data-period-start="([^"]*)"[^>]*aria-pressed="(\w+)"', page)
    assert starts == [
        ("2026-02-10", "false"),
        ("2025-12-10", "true"),
        ("2025-03-10", "false"),
        ("", "false"),
    ]
    for label in ("최근 1개월", "최근 3개월", "최근 1년", "전체"):
        assert label in page


def test_panel_takes_dates_course_and_status_from_current_list(rf):
    page = render(
        rf,
        course="python",
        status="reviewing",
        contact_date_from="2026-01-05",
        contact_date_to="2026-01-31",
        q="홍길동",
    )

    assert attribute(tag(page, 'name="contact_date_from"'), "value") == "2026-01-05"
    assert attribute(tag(page, 'name="contact_date_to"'), "value") == "2026-01-31"
    assert attribute(tag(page, 'name="course"'), "value") == "python"
    assert attribute(tag(page, 'name="status"'), "value") == "reviewing"
    assert 'aria-pressed="true"' not in page
    # 검색어는 Sheets 내보내기의 조건이 아니다. 폼에 싣지 않는다.
    assert 'name="q"' not in page


def test_panel_ignores_unreadable_date_from_list(rf):
    page = render(rf, contact_date_from="어제", contact_date_to="2026-13-01")

    assert attribute(tag(page, 'name="contact_date_from"'), "value") == "2025-12-10"
    assert attribute(tag(page, 'name="contact_date_to"'), "value") == ""


def test_panel_escapes_values_from_query_string(rf):
    page = render(rf, course='"><script>alert(1)</script>')

    assert "<script>alert(1)</script>" not in page
    assert attribute(tag(page, 'name="course"'), "value") == '"><script>alert(1)</script>'


def test_panel_warns_that_tab_is_replaced(rf):
    page = render(rf)

    assert "탭 전체가 교체됩니다" in page
    assert "고른 기간의 신청만 시트에 남습니다" in page


def test_panel_loads_its_own_script_and_style(rf):
    page = render(rf)

    assert '<link rel="stylesheet" href="/static/exports/panel.css">' in page
    # api.js는 바탕 템플릿이 본문 끝에서 싣는다. defer여야 그 뒤에 실행된다.
    assert '<script src="/static/exports/panel.js" defer></script>' in page
    assert finders.find("exports/panel.css")
    assert finders.find("exports/panel.js")


@pytest.mark.parametrize(
    ("day", "months", "expected"),
    [
        (date(2026, 3, 10), 3, date(2025, 12, 10)),
        (date(2026, 3, 10), 12, date(2025, 3, 10)),
        (date(2026, 5, 31), 3, date(2026, 2, 28)),
        (date(2024, 3, 31), 1, date(2024, 2, 29)),
        (date(2026, 1, 15), 1, date(2025, 12, 15)),
    ],
)
def test_months_ago_clamps_to_end_of_month(day, months, expected):
    assert exports_panel.months_ago(day, months) == expected


def test_panel_script_turns_button_back_on_after_any_outcome():
    script = Path(finders.find("exports/panel.js")).read_text()

    # 요청이나 결과 표시가 예외로 끝나도 버튼이 꺼진 채 남지 않는다. 동작은 브라우저에서 확인한다.
    request_at = script.index("window.api.request(")
    assert script.rindex("try {", 0, request_at) > script.index("submit.disabled = true")
    after = script[request_at:]
    assert after.index("} catch (error) {") < after.index("} finally {")
    assert "submit.disabled = false" in after[after.index("} finally {") :]
    assert script.count("submit.disabled = false") == 1


NUL_PARAMS = {
    "course": "가\x00나",
    "status": "rec\x00eived",
    "q": "홍\x00길동",
    "mail": "mis\x00sed",
    "ordering": "\x00contact_date",
    "contact_date_from": "2026-03-01\x00",
    "contact_date_to": "\x002026-03-31",
    "이\x00름": "값\x00",
}


def test_panel_never_puts_nul_in_page(rf):
    # NUL은 HTML에 둘 수 없다. 목록 화면이 입력란에 되돌려 보여 줄 때와 같이 뺀다.
    page = render(rf, **NUL_PARAMS)

    assert "\x00" not in page
    assert "%00" not in page
    assert "&#0;" not in page and "&#x0;" not in page


def test_panel_keeps_rest_of_value_when_dropping_nul(rf):
    page = render(rf, **NUL_PARAMS)

    assert 'name="course" value="가나"' in page
    assert 'name="status" value="received"' in page
    query = parse_qs(urlsplit(attribute(tag(page, "data-export-csv"), "href")).query)
    assert query == {
        "course": ["가나"],
        "status": ["received"],
        "q": ["홍길동"],
        "mail": ["missed"],
        "ordering": ["contact_date"],
        "contact_date_from": ["2026-03-01"],
        "contact_date_to": ["2026-03-31"],
        "이름": ["값"],
    }
    # 날짜도 NUL을 뺀 값으로 읽는다.
    assert attribute(tag(page, 'id="export-date-from"'), "value") == "2026-03-01"
    assert attribute(tag(page, 'id="export-date-to"'), "value") == "2026-03-31"

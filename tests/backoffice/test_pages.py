"""관리자 화면의 페이지(docs/spec.md 3절, 6절)."""

import re
from datetime import date
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pytest
from pytest_django.asserts import assertTemplateNotUsed, assertTemplateUsed

from accounts.forms import LOGIN_ERROR
from applications import selectors, services
from tests.factories import make_application, make_course, make_notice, make_user

pytestmark = pytest.mark.django_db

LIST_URL = "/manage/"
LOGIN_URL = "/manage/login/"
LOGOUT_URL = "/manage/logout/"

TODAY = date(2026, 3, 10)
YESTERDAY = date(2026, 3, 9)
PARTIAL = {"X-Partial": "list"}


def detail_url(application) -> str:
    return f"/manage/applications/{application.pk}/"


def html(response) -> str:
    return response.content.decode()


def links(response) -> list[str]:
    """페이지에 있는 링크의 주소들."""
    return [unescape(href) for href in re.findall(r'href="([^"]*)"', html(response))]


def query_of(href: str) -> dict[str, str]:
    return {key: values[-1] for key, values in parse_qs(urlsplit(href).query).items()}


# 접근


def test_auth01_list_page_redirects_anonymous_to_login(client):
    response = client.get(LIST_URL + "?status=received")
    assert response.status_code == 302
    assert response["Location"].startswith(LOGIN_URL + "?next=")


def test_auth01_detail_page_redirects_anonymous_to_login(client):
    application = make_application()
    response = client.get(detail_url(application))
    assert response.status_code == 302
    assert response["Location"].startswith(LOGIN_URL + "?next=")


def test_auth01_deactivated_staff_is_sent_to_login(staff_client, staff):
    application = make_application()
    assert staff_client.get(LIST_URL).status_code == 200

    staff.is_active = False
    staff.save()

    for url in (LIST_URL, detail_url(application)):
        response = staff_client.get(url)
        assert response.status_code == 302
        assert response["Location"].startswith(LOGIN_URL)


def test_login_page_renders_and_logs_in(client):
    make_user(email="staff@example.com", password="right-password")

    response = client.get(LOGIN_URL)
    assert response.status_code == 200
    page = html(response)
    assert 'name="username"' in page
    assert 'type="password"' in page
    assert "csrfmiddlewaretoken" in page

    # 실패 문구는 폼의 것을 그대로 보여 준다.
    response = client.post(LOGIN_URL, {"username": "staff@example.com", "password": "wrong"})
    assert response.status_code == 200
    assert LOGIN_ERROR in html(response)

    response = client.post(
        LOGIN_URL, {"username": "staff@example.com", "password": "right-password"}
    )
    assert response.status_code == 302
    assert response["Location"] == LIST_URL
    assert client.get(LIST_URL).status_code == 200


def test_logout_is_post_form_with_csrf(staff_client, staff):
    page = html(staff_client.get(LIST_URL))
    assert staff.name in page
    form_start = page.index(f'<form method="post" action="{LOGOUT_URL}"')
    form = page[form_start : page.index("</form>", form_start)]
    assert "csrfmiddlewaretoken" in form

    # 주소를 여는 것만으로는 로그아웃되지 않는다.
    assert staff_client.get(LOGOUT_URL).status_code == 405
    assert staff_client.get(LIST_URL).status_code == 200

    response = staff_client.post(LOGOUT_URL)
    assert response.status_code == 302
    assert staff_client.get(LIST_URL).status_code == 302


# 신청 목록


def test_list_page_shows_rows_with_notice_labels(staff_client, staff):
    course = make_course(title="인공지능 첫걸음")
    missed = make_application(
        course=course, name="김하나", email="hana@example.com", contact_date=YESTERDAY
    )
    scheduled = make_application(
        course=course, name="이두리", contact_date=date(2026, 3, 20), status="reviewing"
    )
    make_notice(scheduled)
    sent = make_application(course=course, name="박세찌", contact_date=TODAY, status="completed")
    make_notice(sent, status="sent")

    response = staff_client.get(LIST_URL)

    assert response.status_code == 200
    page = html(response)
    for text in ("인공지능 첫걸음", "김하나", "hana@example.com", "이두리", "박세찌", "2026-03-20"):
        assert text in page
    assert [row["notice_label"] for row in response.context["rows"]] == [
        "발송 완료",
        "예정",
        "미발송",
    ]
    # 행마다 그 신청의 문구가 있다. 필터의 선택지와 섞이지 않게 칸의 표시로 찾는다.
    positions = [
        page.index(text)
        for text in (
            "박세찌",
            ">발송 완료</span>",
            "이두리",
            ">예정</span>",
            "김하나",
            ">미발송</span>",
        )
    ]
    assert positions == sorted(positions)
    assert "전체 3건" in page
    # 번호가 상세로 가는 링크다.
    assert any(href.startswith(detail_url(missed)) for href in links(response))
    # 목록에서 상태를 바로 바꾼다. 지금의 상태가 골라져 있다.
    assert f'data-url="/api/v1/manage/applications/{scheduled.pk}/"' in page
    assert re.search(r'<option value="reviewing"\s+selected>확인중</option>', page)


def test_mail06_list_page_shows_failure_tone_as_text(staff_client):
    course = make_course()
    assert "주소 확인" not in html(staff_client.get(LIST_URL))
    assert "발송 오류" not in html(staff_client.get(LIST_URL))

    refused = make_application(course=course, name="주소가틀린사람", contact_date=TODAY)
    make_notice(refused, status="failed", error_kind="SMTPRecipientsRefused")
    broken = make_application(course=course, name="서버가아픈사람", contact_date=TODAY)
    make_notice(broken, status="failed", error_kind="TimeoutError")

    response = staff_client.get(LIST_URL)

    page = html(response)
    rows = {row["application"].pk: row for row in response.context["rows"]}
    assert rows[refused.pk]["notice_label"] == rows[broken.pk]["notice_label"] == "실패"
    assert rows[refused.pk]["failure_label"] == "주소 확인"
    assert rows[broken.pk]["failure_label"] == "발송 오류"
    # 색만이 아니라 글자로 보인다. 최근 접수가 먼저다.
    assert page.index("서버가아픈사람") < page.index("발송 오류") < page.index("주소가틀린사람")
    assert page.index("주소가틀린사람") < page.index("주소 확인")
    assert "SMTP" not in page and "TimeoutError" not in page

    # 필터 "실패"는 안내의 값이 실패인 신청과 같다.
    make_application(course=course, contact_date=YESTERDAY)
    filtered = staff_client.get(LIST_URL, {"mail": "failed"})
    assert {row["application"].pk for row in filtered.context["rows"]} == {refused.pk, broken.pk}


def test_list_page_keeps_filters_in_page_links(staff_client):
    course = make_course(slug="course-a")
    for _ in range(21):
        make_application(course=course)
    make_application(course=course, status="reviewing")
    filters = {
        "course": "course-a",
        "status": "received",
        "q": "applicant",
        "ordering": "contact_date",
    }

    response = staff_client.get(LIST_URL, filters)

    assert response.context["page"].paginator.count == 21
    assert len(response.context["rows"]) == 20
    hrefs = links(response)
    next_pages = [href for href in hrefs if query_of(href).get("page") == "2"]
    assert next_pages
    for href in next_pages:
        assert query_of(href) == {**filters, "page": "2"}
    # 정렬의 링크도 필터를 유지하고 첫 페이지로 간다.
    sorts = [href for href in hrefs if query_of(href).get("ordering") == "-contact_date"]
    assert sorts
    for href in sorts:
        assert query_of(href) == {**filters, "ordering": "-contact_date"}
    # 상세로 가는 링크가 돌아올 목록의 주소를 가지고 간다.
    details = [href for href in hrefs if href.startswith("/manage/applications/")]
    assert len(details) == 20
    assert query_of(query_of(details[0])["next"]) == filters

    second = staff_client.get(LIST_URL, {**filters, "page": "2"})
    assert len(second.context["rows"]) == 1
    previous = [href for href in links(second) if query_of(href).get("page") == "1"]
    assert previous and query_of(previous[0]) == {**filters, "page": "1"}


def test_list_page_with_partial_header_returns_fragment_only(staff_client):
    application = make_application(name="김하나")

    response = staff_client.get(LIST_URL, headers=PARTIAL)

    assert response.status_code == 200
    assertTemplateUsed(response, "backoffice/_application_list.html")
    assertTemplateNotUsed(response, "backoffice/base.html")
    assertTemplateNotUsed(response, "exports/_panel.html")
    page = html(response)
    assert "<html" not in page and "<form" not in page
    # 조각에는 표, 건수, 페이지 이동이 모두 든다.
    assert "김하나" in page
    assert "전체 1건" in page
    assert "1 / 1 페이지" in page
    assert detail_url(application) in page
    # 같은 주소가 헤더에 따라 다른 것을 준다. 브라우저가 둘을 섞어 쓰지 않게 한다.
    assert "X-Partial" in response["Vary"]

    full = staff_client.get(LIST_URL)
    assertTemplateUsed(full, "backoffice/_application_list.html")
    assertTemplateUsed(full, "backoffice/base.html")
    assert "X-Partial" in full["Vary"]


def test_list_page_clamps_page_after_last_row_is_gone(staff_client, staff):
    course = make_course()
    applications = [make_application(course=course) for _ in range(21)]
    oldest = applications[0]

    for headers in ({}, PARTIAL):
        response = staff_client.get(LIST_URL, {"page": "2"}, headers=headers)
        assert response.context["page"].number == 2
        assert [row["application"].pk for row in response.context["rows"]] == [oldest.pk]

    services.delete_application(application_id=oldest.pk, actor=staff)

    # 지금 페이지가 비면 마지막으로 유효한 페이지를 보여 준다.
    for headers in ({}, PARTIAL):
        response = staff_client.get(LIST_URL, {"page": "2"}, headers=headers)
        assert response.status_code == 200
        assert response.context["page"].number == 1
        assert len(response.context["rows"]) == 20
        assert 'data-page="1"' in html(response)

    assert staff_client.get(LIST_URL, {"page": "abc"}).context["page"].number == 1
    # 결과가 없어도 페이지는 열린다.
    empty = staff_client.get(LIST_URL, {"status": "completed", "page": "3"})
    assert empty.status_code == 200
    assert empty.context["rows"] == []
    assert "전체 0건" in html(empty)


def test_list_page_with_bad_filter_shows_error_not_500(staff_client):
    make_application(name="김하나")

    for headers in ({}, PARTIAL):
        response = staff_client.get(
            LIST_URL,
            {"ordering": "name", "mail": "sent", "contact_date_from": "어제"},
            headers=headers,
        )
        assert response.status_code == 400
        page = html(response)
        assert selectors.MSG_BAD_ORDERING in page
        assert selectors.MSG_BAD_MAIL in page
        assert selectors.MSG_BAD_DATE in page
        assert response.context["rows"] == []
        assert "김하나" not in page


def test_list_page_filter_form_keeps_current_values(staff_client):
    make_course(slug="hidden-course", title="공개하지 않은 교육", is_published=False)

    response = staff_client.get(
        LIST_URL, {"course": "hidden-course", "q": "김 하나", "contact_date_to": "2026-03-15"}
    )

    page = html(response)
    assert '<form method="get"' in page
    # 교육은 공개 여부와 무관하게 전부 고를 수 있다.
    assert re.search(r'<option value="hidden-course"\s+selected>공개하지 않은 교육</option>', page)
    assert 'value="김 하나"' in page
    assert 'value="2026-03-15"' in page
    for name in (
        "course",
        "status",
        "contact_date_from",
        "contact_date_to",
        "mail",
        "q",
        "ordering",
    ):
        assert f'name="{name}"' in page


def test_list_page_includes_export_panel(staff_client):
    response = staff_client.get(LIST_URL)

    assertTemplateUsed(response, "exports/_panel.html")


def test_page_views_do_not_change_data(staff_client):
    application = make_application(name="원래 이름")

    for url in (LIST_URL, detail_url(application)):
        for method in (
            staff_client.post,
            staff_client.put,
            staff_client.patch,
            staff_client.delete,
        ):
            response = method(url, {"name": "새 이름", "status": "completed"})
            assert response.status_code == 405

    saved = selectors.get_application(application.pk)
    assert (saved.name, saved.status) == ("원래 이름", "received")

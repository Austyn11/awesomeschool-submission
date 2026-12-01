"""관리자 화면의 페이지(docs/spec.md 3절, 6절)."""

import re
from datetime import date
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pytest
from pytest_django.asserts import assertTemplateNotUsed, assertTemplateUsed

from accounts.forms import LOGIN_ERROR
from applications import selectors, services
from tests.factories import (
    make_application,
    make_closed_course,
    make_course,
    make_notice,
    make_user,
)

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
    # 머리글의 정렬 링크도 필터를 유지하고 첫 페이지로 간다.
    sorts = [href for href in hrefs if query_of(href).get("ordering") == "-name"]
    assert len(sorts) == 1
    assert query_of(sorts[0]) == {**filters, "ordering": "-name"}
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


def test_list_page_treats_page_last_like_other_non_numbers(staff_client):
    # 숫자가 아닌 page는 첫 페이지로 맞춘다. "last"를 따로 해석하지 않는다(목록 API는 404).
    for _ in range(21):
        make_application()

    for headers in ({}, PARTIAL):
        response = staff_client.get(LIST_URL, {"page": "last"}, headers=headers)
        assert response.status_code == 200
        assert response.context["page"].number == 1
        assert len(response.context["rows"]) == 20


@pytest.mark.parametrize("parameter", ["q", "course"])
def test_list_page_with_nul_character_shows_error_not_500(staff_client, parameter):
    make_application(name="김하나")

    for headers in ({}, PARTIAL):
        response = staff_client.get(LIST_URL, {parameter: "가\x00나"}, headers=headers)
        assert response.status_code == 400
        page = html(response)
        # 다른 조회 조건의 오류와 같다. 문구는 한 번, 목록은 비어 있다.
        assert page.count(selectors.MSG_BAD_TEXT) == 1
        assert response.context["rows"] == []
        assert "김하나" not in page
        assert "\x00" not in page


def test_list_page_with_bad_filter_shows_error_not_500(staff_client):
    make_application(name="김하나")

    for headers in ({}, PARTIAL):
        response = staff_client.get(
            LIST_URL,
            {"ordering": "address", "mail": "due_today", "contact_date_from": "어제"},
            headers=headers,
        )
        assert response.status_code == 400
        page = html(response)
        # 문구는 한 번만 보인다. 페이지는 입력란 옆에, 조각은 목록 위에.
        assert page.count(selectors.MSG_BAD_ORDERING) == 1
        assert selectors.MSG_BAD_MAIL in page
        assert selectors.MSG_BAD_DATE in page
        assert response.context["rows"] == []
        assert "김하나" not in page


def test_list_page_filter_form_keeps_current_values(staff_client):
    make_course(slug="python-basics", title="파이썬 기초")

    response = staff_client.get(
        LIST_URL, {"course": "python-basics", "q": "김 하나", "contact_date_to": "2026-03-15"}
    )

    page = html(response)
    assert '<form method="get"' in page
    assert re.search(r'<option value="python-basics"\s+selected>파이썬 기초</option>', page)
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


# 신청 상세


def test_detail_page_shows_fields_logs_and_notices(staff_client, staff):
    course = make_course(title="인공지능 첫걸음")
    application = make_application(
        course=course,
        name="김하나",
        email="hana@example.com",
        address="서울시 종로구 1번지",
        contact_date=TODAY,
    )
    make_notice(application, status="failed", error_kind="SMTPRecipientsRefused", attempts=3)
    other = make_user(name="다른 담당자")
    services.update_application(
        application_id=application.pk,
        actor=other,
        changes={"status": "reviewing"},
        note="전화로 확인함",
    )
    services.request_manual_notice(application_id=application.pk, actor=staff)

    response = staff_client.get(detail_url(application))

    assert response.status_code == 200
    page = html(response)
    # 수정 폼에 지금의 값이 들어 있다.
    for text in (
        "인공지능 첫걸음",
        'value="김하나"',
        'value="hana@example.com"',
        'value="서울시 종로구 1번지"',
        'value="2026-03-10"',
    ):
        assert text in page
    assert re.search(r'<option value="reviewing"\s+selected>확인중</option>', page)
    assert 'name="note"' in page
    assert f'data-url="/api/v1/manage/applications/{application.pk}/"' in page
    assert f'data-notice-url="/api/v1/manage/applications/{application.pk}/notice/"' in page
    assert "안내 메일 발송" in page
    assert response.context["notice_label"] == "예정"

    # 상태 이력: 이전 상태, 새 상태, 바꾼 사람, 메모
    history = page[page.index('id="status-logs"') : page.index('id="contact-notices"')]
    for text in ("접수", "확인중", "다른 담당자", "전화로 확인함"):
        assert text in history

    # 안내 기록: 구분, 누른 사람, 결과. 최근 것이 먼저다.
    records = page[page.index('id="contact-notices"') :]
    positions = [records.index(text) for text in ("수동", staff.name, "대기", "자동", "주소 확인")]
    assert positions == sorted(positions)
    assert "실패" in records
    assert "SMTP" not in page


def test_data01_detail_page_of_deleted_application_is_404(staff_client, staff):
    application = make_application()
    assert staff_client.get(detail_url(application)).status_code == 200

    services.delete_application(application_id=application.pk, actor=staff)

    assert staff_client.get(detail_url(application)).status_code == 404


def test_detail_page_has_delete_dialog_with_irreversible_warning(staff_client):
    application = make_application()

    page = html(staff_client.get(detail_url(application)))

    dialog = page[page.index('<dialog id="delete-dialog"') :]
    dialog = dialog[: dialog.index("</dialog>")]
    assert "되돌릴 수 없습니다" in dialog
    assert "data-delete-confirm" in dialog
    assert "data-dialog-cancel" in dialog
    # 확인 창을 여는 버튼은 창 밖에 있다. 확인을 눌러야 지운다.
    assert "data-delete-open" in page and "data-delete-open" not in dialog
    # 다시 보내기의 확인도 같은 방식이다.
    assert '<dialog id="resend-dialog"' in page
    # 화면 전용의 변경 경로가 없다. POST 폼은 로그아웃 하나다.
    assert page.count('method="post"') == 1


@pytest.mark.parametrize(
    "next_url",
    [
        "https://evil.example/manage/",
        "//evil.example/manage/",
        "/\\evil.example/manage/",
        "/courses/some-course/",
        "javascript:alert(1)",
        "manage/",
        "",
        # 같은 사이트의 /manage/ 아래라도 목록의 주소가 아니면 쓰지 않는다.
        "/manage/applications/3/",
        "/manage/login/",
        "/manage/logout/",
        "/manage/../courses/some-course/",
        "/manage/x?page=2",
        "/manage/%2e%2e/",
    ],
)
def test_detail_page_ignores_external_next(staff_client, next_url):
    application = make_application()

    response = staff_client.get(detail_url(application), {"next": next_url})

    assert response.status_code == 200
    assert response.context["list_url"] == LIST_URL
    assert f'data-list-url="{LIST_URL}"' in html(response)
    assert "evil.example" not in html(response)
    assert "javascript:" not in html(response)


def test_detail_page_keeps_list_address_from_next(staff_client):
    application = make_application()
    came_from = "/manage/?status=received&q=김&page=2"

    response = staff_client.get(detail_url(application), {"next": came_from})

    assert response.context["list_url"] == came_from
    assert came_from in [unescape(href) for href in links(response)]
    assert 'data-list-url="/manage/?status=received&amp;q=김&amp;page=2"' in html(response)


# 미처리 신청(APP-10)


def test_app10_list_page_shows_closed_instead_of_status_select(staff_client):
    closed = make_application(
        course=make_closed_course(), name="김미처리", contact_date=YESTERDAY, status="reviewing"
    )
    active = make_application(name="이진행", contact_date=TODAY)

    response = staff_client.get(LIST_URL)

    page = html(response)
    # 미처리가 된 행에는 상태를 고르는 칸이 없고 "미처리" 표시가 있다.
    assert f'data-url="/api/v1/manage/applications/{closed.pk}/"' not in page
    assert f'data-url="/api/v1/manage/applications/{active.pk}/"' in page
    assert ">미처리</span>" in page
    # 상태 필터에서 미처리를 고를 수 있다.
    assert re.search(r'<option value="closed"\s*>미처리</option>', page)


def test_app10_list_page_filters_closed_applications(staff_client):
    closed = make_application(course=make_closed_course(), contact_date=YESTERDAY)
    make_application(contact_date=TODAY)

    response = staff_client.get(LIST_URL, {"status": "closed"})

    assert [row["application"].pk for row in response.context["rows"]] == [closed.pk]
    assert re.search(r'<option value="closed"\s+selected>미처리</option>', html(response))


def test_app10_detail_page_of_closed_application_locks_the_form(staff_client):
    application = make_application(
        course=make_closed_course(), contact_date=YESTERDAY, name="김미처리"
    )

    page = html(staff_client.get(detail_url(application)))

    assert "미처리 신청입니다" in page
    assert "<fieldset disabled" in page
    assert "data-save" not in page
    # 삭제와 안내 보내기는 그대로 쓸 수 있다.
    assert "data-notice-send" in page
    assert "data-delete-open" in page


def test_app10_detail_page_of_active_application_is_editable(staff_client):
    application = make_application(contact_date=TODAY)

    page = html(staff_client.get(detail_url(application)))

    assert "미처리 신청입니다" not in page
    assert "<fieldset disabled" not in page
    assert "data-save" in page


def test_app10_completed_application_after_the_deadline_locks_date_and_status_only(staff_client):
    application = make_application(
        course=make_closed_course(), contact_date=YESTERDAY, status="completed"
    )

    page = html(staff_client.get(detail_url(application)))

    assert "모집 마감일이 지난 신청입니다" in page
    assert re.search(r'id="edit-contact-date"[^>]*disabled', page)
    assert re.search(r'id="edit-status"[^>]*disabled', page)
    # 이름, 이메일, 주소는 고칠 수 있다.
    assert "<fieldset disabled" not in page
    assert not re.search(r'id="edit-name"[^>]*disabled', page)
    assert "data-save" in page


def test_app10_list_page_has_no_status_select_for_completed_application_after_the_deadline(
    staff_client,
):
    make_application(course=make_closed_course(), contact_date=YESTERDAY, status="completed")
    editable = make_application(contact_date=TODAY, status="completed")

    page = html(staff_client.get(LIST_URL))

    assert page.count("data-status-select") == 1
    assert f'aria-label="신청 {editable.pk}의 상태"' in page


def test_list_page_course_filter_lists_courses_in_portal_order(staff_client):
    # 오늘은 2026-03-10이다. 포털의 교육 목록과 같은 교육이 같은 순서로 나온다.
    make_course(slug="closed", title="마감된 교육", application_deadline=date(2026, 3, 9))
    make_course(slug="far", title="먼 교육", application_deadline=date(2026, 7, 1))
    make_course(slug="near", title="가까운 교육", application_deadline=date(2026, 4, 1))

    response = staff_client.get(LIST_URL)

    assert [course.slug for course in response.context["courses"]] == ["near", "far", "closed"]


def test_list_page_every_column_has_ascending_and_descending_buttons(staff_client):
    # 정렬은 표의 머리글에서 한다. 칸마다 ▲와 ▼가 있고, 위의 필터에는 정렬 상자가 없다.
    make_application()

    response = staff_client.get(LIST_URL, {"ordering": "-name", "status": "received"})

    page = html(response)
    head = re.search(r"<thead>.*?</thead>", page, re.S).group(0)
    labels = ["번호", "교육", "이름", "이메일", "연락 가능 날짜", "상태", "안내 메일", "접수 시각"]
    assert [column["label"] for column in response.context["columns"]] == labels
    assert head.count("data-sort") == 16
    for label in labels:
        assert f'aria-label="{label} 오름차순으로 정렬"' in head
        assert f'aria-label="{label} 내림차순으로 정렬"' in head
    # 지금의 정렬은 그 칸에만 표시된다.
    assert head.count("aria-sort=") == 1
    assert 'aria-sort="descending"' in head
    assert head.count('aria-current="true"') == 1
    assert "filter-ordering" not in page
    # "조회"를 눌러도 정렬이 유지되게 필터 폼이 지금의 값을 함께 보낸다.
    assert re.search(
        r'<input type="hidden" name="ordering" value="-name" data-ordering-field>', page
    )


def test_list_page_sort_request_can_return_only_the_list(staff_client):
    # 머리글의 링크를 스크립트가 가로채 목록 조각만 다시 받는다.
    make_application()

    partial = staff_client.get(LIST_URL, {"ordering": "-mail"}, headers={"X-Partial": "list"})

    assert partial.status_code == 200
    assert "data-list-fragment" in html(partial)
    assert "data-sort" in html(partial)
    assert "<form" not in html(partial)


def test_list_page_shows_the_list_before_the_export_panel(staff_client):
    # 담당자가 먼저 보는 것은 목록이다. 내보내기 영역은 그 아래에 둔다.
    make_application()

    page = html(staff_client.get(LIST_URL))

    assert page.index('id="application-list"') < page.index('class="export-panel"')


def test_list_page_has_no_bulk_notice_controls(staff_client):
    # 안내 메일은 신청 상세에서 한 건씩 보낸다. 목록에는 고르는 칸도 여러 건 발송 버튼도 없다.
    make_application()

    page = html(staff_client.get(LIST_URL))

    assert "data-bulk-notice" not in page
    assert "data-bulk-url" not in page
    assert 'type="checkbox"' not in page


def test_detail_page_asks_before_sending_a_notice(staff_client):
    # 발송 버튼은 바로 보내지 않고 확인 창을 먼저 연다.
    application = make_application()

    page = html(staff_client.get(f"/manage/applications/{application.pk}/"))

    assert re.search(r"<button[^>]*data-notice-send[^>]*>안내 메일 발송</button>", page)
    dialog = re.search(r'<dialog id="send-dialog".*?</dialog>', page, re.S).group(0)
    assert "안내 메일을 수동으로 발송할까요?" in dialog
    assert "data-send-confirm" in dialog
    assert "data-dialog-cancel" in dialog


def test_list_page_rows_can_be_opened_by_clicking_anywhere(staff_client):
    # 줄에 표시를 두고 스크립트가 그 줄의 번호 링크로 보낸다. 링크는 그대로 있어 스크립트가
    # 없어도, 키보드로도 들어갈 수 있다.
    application = make_application()

    page = html(staff_client.get(LIST_URL))

    row = re.search(r"<tr data-row-link>.*?</tr>", page, re.S).group(0)
    assert re.search(
        rf'<a href="/manage/applications/{application.pk}/\?next=[^"]*" data-row-target>', row
    )


def test_detail_page_date_input_only_offers_dates_in_range(staff_client):
    # 오늘은 2026-03-10이다. 달력에서 내일부터 모집 마감 7일 전까지만 고를 수 있다.
    # 화면의 편의이고, 범위 밖의 값은 서비스가 거절한다.
    course = make_course(application_deadline=date(2026, 6, 15))
    application = make_application(course=course, contact_date=date(2026, 3, 20))

    page = html(staff_client.get(f"/manage/applications/{application.pk}/"))

    field = re.search(r'<input type="date" id="edit-contact-date"[^>]*>', page).group(0)
    assert 'min="2026-03-11"' in field
    assert 'max="2026-06-08"' in field


def test_list_page_empty_row_spans_the_eight_columns(staff_client):
    page = html(staff_client.get(LIST_URL))

    assert 'colspan="8" class="bo-empty"' in page


def test_list_page_email_cell_is_left_out_of_row_click(staff_client):
    # 이메일은 두 번 눌러 골라 복사할 수 있어야 한다.
    make_application(email="copy@example.com")

    page = html(staff_client.get(LIST_URL))

    assert "<td data-no-row-link>copy@example.com</td>" in page


def test_detail_page_locks_date_when_no_date_can_be_chosen(staff_client):
    # 오늘은 2026-03-10이다. 모집 마감이 3월 17일이면 마지막 연락 가능 날짜가 오늘이라
    # 내일 이후로 옮길 날짜가 없다. 고를 수 있다고 안내하지 않고 이유를 보여 준다.
    course = make_course(application_deadline=date(2026, 3, 17))
    application = make_application(course=course, contact_date=date(2026, 3, 10))

    page = html(staff_client.get(f"/manage/applications/{application.pk}/"))

    field = re.search(r'<input type="date" id="edit-contact-date"[^>]*>', page).group(0)
    assert " disabled" in field
    assert "고를 수 있는 날짜가 남지 않아 옮길 수 없습니다" in page
    assert "까지 고를 수 있습니다" not in page


def test_detail_page_tells_when_a_manual_notice_is_still_waiting(staff_client, staff):
    application = make_application()
    assert "발송을 기다리는 안내 메일이 있습니다" not in html(
        staff_client.get(f"/manage/applications/{application.pk}/")
    )

    make_notice(application, kind="manual", status="pending", requested_by=staff)

    page = html(staff_client.get(f"/manage/applications/{application.pk}/"))
    assert "발송을 기다리는 안내 메일이 있습니다" in page


def test_staff_not_found_page_links_back_to_the_application_list(staff_client):
    response = staff_client.get("/manage/applications/999999/")

    assert response.status_code == 404
    page = html(response)
    assert 'href="/manage/"' in page
    assert "신청 목록으로" in page

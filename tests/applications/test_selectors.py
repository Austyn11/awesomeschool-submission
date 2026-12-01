from datetime import date

import pytest

from applications.models import Application
from applications.selectors import (
    ORDERING_CHOICES,
    get_application,
    list_applications,
    status_label,
)
from applications.services import delete_application
from common.errors import ValidationFailed
from tests.factories import kst, make_application, make_closed_course, make_course

pytestmark = pytest.mark.django_db


def ids(filters=None):
    return [application.pk for application in list_applications(filters)]


def errors_of(filters):
    with pytest.raises(ValidationFailed) as caught:
        list_applications(filters)
    return caught.value.errors


def test_list_without_filters_returns_all_newest_first(frozen_today):
    first = make_application()
    frozen_today.shift(60)
    second = make_application()
    third = make_application()

    assert ids() == [third.pk, second.pk, first.pk]
    assert ids({}) == ids(None)


def test_list_filters_by_course_and_status():
    ai, web = make_course(slug="ai"), make_course(slug="web")
    ai_received = make_application(course=ai)
    ai_completed = make_application(course=ai, status="completed")
    web_completed = make_application(course=web, status="completed")

    assert set(ids({"course": "ai"})) == {ai_received.pk, ai_completed.pk}
    assert set(ids({"status": "completed"})) == {ai_completed.pk, web_completed.pk}
    assert ids({"course": "ai", "status": "completed"}) == [ai_completed.pk]
    assert ids({"course": "no-such-course"}) == []


def test_list_contact_date_range_includes_both_ends():
    made = {
        day: make_application(contact_date=date(2026, 3, day)).pk for day in (9, 10, 11, 12, 13)
    }

    as_text = ids({"contact_date_from": "2026-03-10", "contact_date_to": "2026-03-12"})
    as_dates = ids({"contact_date_from": date(2026, 3, 10), "contact_date_to": date(2026, 3, 12)})

    assert set(as_text) == set(as_dates) == {made[10], made[11], made[12]}
    assert set(ids({"contact_date_from": "2026-03-12"})) == {made[12], made[13]}
    assert set(ids({"contact_date_to": "2026-03-09"})) == {made[9]}


def test_list_search_matches_name_or_email_case_insensitively():
    by_name = make_application(name="김민수", email="a@example.com")
    by_email = make_application(name="이영희", email="minsu.lee@example.com")
    make_application(name="박철수", email="c@example.com")

    assert ids({"q": "민수"}) == [by_name.pk]
    assert ids({"q": " MINSU "}) == [by_email.pk]
    assert ids({"q": "없는사람"}) == []


def test_list_ordering_breaks_ties_by_id():
    same_day = [make_application(contact_date=date(2026, 3, 12)).pk for _ in range(3)]
    earlier = make_application(contact_date=date(2026, 3, 11)).pk

    assert ids({"ordering": "contact_date"}) == [earlier, *same_day]
    assert ids({"ordering": "-contact_date"}) == [*reversed(same_day), earlier]
    # 접수 시각이 모두 같다(시각을 고정했다). 번호가 순서를 정한다.
    assert ids({"ordering": "created_at"}) == [*same_day, earlier]
    assert ids({"ordering": "-created_at"}) == [earlier, *reversed(same_day)]
    # 첫 값이 기본이다. 여덟 기준마다 오름차순과 내림차순이 있다.
    assert ORDERING_CHOICES[0] == "-created_at"
    assert set(ORDERING_CHOICES) == {
        f"{sign}{field}"
        for field in (
            "id",
            "course",
            "name",
            "email",
            "contact_date",
            "status",
            "mail",
            "created_at",
        )
        for sign in ("", "-")
    }


def test_list_rejects_unknown_ordering_mail_and_status():
    assert errors_of({"ordering": "address"}) == {"ordering": ["지원하지 않는 정렬입니다."]}
    assert errors_of({"mail": "due_today"}) == {"mail": ["지원하지 않는 안내 조건입니다."]}
    assert errors_of({"status": "canceled"}) == {"status": ["지원하지 않는 상태입니다."]}
    assert set(errors_of({"ordering": "x", "mail": "y", "status": "z"})) == {
        "ordering",
        "mail",
        "status",
    }


def test_list_rejects_malformed_dates():
    message = ["날짜 형식이 올바르지 않습니다."]
    assert errors_of({"contact_date_from": "2026-13-40"}) == {"contact_date_from": message}
    assert errors_of({"contact_date_to": "내일"}) == {"contact_date_to": message}


@pytest.mark.parametrize("key", ["q", "course"])
def test_list_rejects_nul_character_in_text_filters(key):
    # PostgreSQL은 문자열의 NUL을 받지 않는다. 쿼리까지 가면 500이 된다.
    make_application()

    assert errors_of({key: "a\x00b"}) == {key: ["쓸 수 없는 문자가 있습니다."]}
    assert errors_of({key: "\x00"}) == {key: ["쓸 수 없는 문자가 있습니다."]}


def test_list_ignores_blank_and_unknown_keys():
    made = make_application()
    filters = {
        "q": "",
        "course": "",
        "status": None,
        "mail": "",
        "ordering": "",
        "contact_date_from": "",
        "page": "3",
        "x": "y",
    }
    assert ids(filters) == [made.pk]


def test_list_accepts_query_dict(rf):
    ai = make_course(slug="ai")
    made = make_application(course=ai)
    make_application()

    request = rf.get("/manage/", {"course": "ai", "page": "1"})

    assert ids(request.GET) == [made.pk]


def test_list_joins_course_without_extra_queries(django_assert_num_queries):
    make_application(course=make_course(title="인공지능 기초"))
    make_application()

    with django_assert_num_queries(1):
        titles = [application.course.title for application in list_applications()]

    assert "인공지능 기초" in titles


def test_get_application_returns_annotated_row(django_assert_num_queries):
    made = make_application(contact_date=date(2026, 3, 9))

    with django_assert_num_queries(1):
        application = get_application(made.pk)
        assert application.course.title
        assert application.notice_state_value == "missed"
        assert application.notice_error_kind == ""


def test_data01_get_application_of_deleted_id_raises_does_not_exist(staff):
    made = make_application()
    delete_application(application_id=made.pk, actor=staff)

    with pytest.raises(Application.DoesNotExist):
        get_application(made.pk)


def test_status_logs_are_newest_first_with_actor(staff, django_assert_num_queries):
    from applications.selectors import status_logs_of
    from applications.services import update_application

    application = make_application()
    other = make_application()
    update_application(application_id=application.pk, actor=staff, changes={"status": "reviewing"})
    update_application(
        application_id=application.pk, actor=staff, changes={"status": "completed"}, note="끝"
    )
    update_application(application_id=other.pk, actor=staff, changes={"status": "reviewing"})

    with django_assert_num_queries(1):
        logs = list(status_logs_of(application))
        actors = [log.changed_by.email for log in logs]

    assert [(log.from_status, log.to_status) for log in logs] == [
        ("reviewing", "completed"),
        ("received", "reviewing"),
    ]
    assert actors == [staff.email, staff.email]


def test_contact_notices_are_newest_first_with_requester(staff, django_assert_num_queries):
    from applications.selectors import contact_notices_of
    from tests.factories import make_notice

    application = make_application()
    other = make_application()
    auto = make_notice(application, status="canceled")
    manual = make_notice(application, kind="manual", requested_by=staff)
    make_notice(other)

    with django_assert_num_queries(1):
        notices = list(contact_notices_of(application))
        requesters = [notice.requested_by for notice in notices]

    assert [notice.pk for notice in notices] == [manual.pk, auto.pk]
    assert requesters == [staff, None]


def test_app10_status_filter_uses_the_shown_state():
    # 오늘은 2026-03-10이다. 완료되지 않은 채 모집 마감일이 지난 신청은 미처리로 보인다.
    received = make_application(contact_date=date(2026, 3, 10))
    reviewing = make_application(contact_date=date(2026, 3, 11), status="reviewing")
    completed = make_application(contact_date=date(2026, 3, 11), status="completed")
    completed_past = make_application(
        course=make_closed_course(), contact_date=date(2026, 3, 9), status="completed"
    )
    closed_received = make_application(course=make_closed_course(), contact_date=date(2026, 3, 9))
    closed_reviewing = make_application(
        course=make_closed_course(), contact_date=date(2026, 3, 1), status="reviewing"
    )

    # 미처리 신청은 저장된 상태(접수, 확인중)의 조건에 나오지 않는다.
    assert ids({"status": "received"}) == [received.pk]
    assert ids({"status": "reviewing"}) == [reviewing.pk]
    assert set(ids({"status": "completed"})) == {completed.pk, completed_past.pk}
    assert set(ids({"status": "closed"})) == {closed_received.pk, closed_reviewing.pk}
    assert len(ids()) == 6


def test_app10_rows_carry_closed_flag_and_shown_status(frozen_today):
    # 오늘은 2026-03-10이다. 미처리의 기준은 연락 가능 날짜가 아니라 교육의 모집 마감일이다.
    closing = make_course(application_deadline=date(2026, 3, 10))
    overdue = make_application(contact_date=date(2026, 3, 9), status="reviewing")
    last_day = make_application(course=closing, contact_date=date(2026, 3, 3), status="reviewing")
    closed = make_application(
        course=make_closed_course(), contact_date=date(2026, 3, 1), status="reviewing"
    )
    done = make_application(
        course=make_closed_course(), contact_date=date(2026, 3, 1), status="completed"
    )

    rows = {application.pk: application for application in list_applications()}

    shown = [(rows[pk].is_closed, status_label(rows[pk])) for pk in (overdue.pk, last_day.pk)]
    # 연락 가능 날짜가 지났어도, 모집 마감일 당일에도 미처리가 아니다.
    assert shown == [(False, "확인중"), (False, "확인중")]
    assert (rows[closed.pk].is_closed, status_label(rows[closed.pk])) == (True, "미처리")
    assert (rows[done.pk].is_closed, status_label(rows[done.pk])) == (False, "완료")
    assert rows[done.pk].is_deadline_passed is True
    assert get_application(closed.pk).is_closed is True

    # 모집 마감일 당일의 신청은 한국 시간 자정이 지나면 미처리로 보인다.
    frozen_today.move_to(kst(2026, 3, 11, 0, 1))
    assert get_application(last_day.pk).is_closed is True
    assert get_application(overdue.pk).is_closed is False
    assert set(ids({"status": "closed"})) == {closed.pk, last_day.pk}


def names(filters):
    return [application.name for application in list_applications(filters)]


def test_list_orders_by_number_name_email_and_course():
    # 한글은 가나다순, 영문은 대소문자를 가리지 않는 순서다.
    ai = make_course(slug="b-course", title="인공지능과 윤리")
    data = make_course(slug="a-course", title="데이터로 생각하기")
    make_application(course=ai, name="홍길동", email="c@example.com")
    make_application(course=data, name="강하늘", email="a@example.com")
    make_application(course=ai, name="alice", email="d@example.com")
    make_application(course=data, name="Bob", email="b@example.com")

    assert names({"ordering": "id"}) == ["홍길동", "강하늘", "alice", "Bob"]
    assert names({"ordering": "-id"}) == ["Bob", "alice", "강하늘", "홍길동"]
    assert names({"ordering": "name"}) == ["강하늘", "홍길동", "alice", "Bob"]
    assert names({"ordering": "-name"}) == ["Bob", "alice", "홍길동", "강하늘"]
    assert names({"ordering": "email"}) == ["강하늘", "Bob", "홍길동", "alice"]
    assert names({"ordering": "-email"}) == ["alice", "홍길동", "Bob", "강하늘"]
    # 교육의 제목 순서다. 같은 교육 안에서는 번호 순서다.
    assert names({"ordering": "course"}) == ["강하늘", "Bob", "홍길동", "alice"]
    assert names({"ordering": "-course"}) == ["alice", "홍길동", "Bob", "강하늘"]


def test_list_orders_by_shown_status_with_closed_last():
    # 오늘은 2026-03-10이다. 화면에 보이는 상태의 순서다: 접수, 확인중, 완료, 미처리.
    yesterday, tomorrow = date(2026, 3, 9), date(2026, 3, 11)
    make_application(
        course=make_closed_course(), name="완료", status="completed", contact_date=yesterday
    )
    make_application(
        course=make_closed_course(), name="미처리", status="reviewing", contact_date=yesterday
    )
    make_application(name="확인중", status="reviewing", contact_date=tomorrow)
    make_application(name="접수", status="received", contact_date=tomorrow)

    assert names({"ordering": "status"}) == ["접수", "확인중", "완료", "미처리"]
    assert names({"ordering": "-status"}) == ["미처리", "완료", "확인중", "접수"]


def test_list_orders_by_notice_state():
    # 안내 메일의 순서다: 예정, 발송 완료, 실패, 미발송.
    from tests.factories import make_notice

    today, tomorrow = date(2026, 3, 10), date(2026, 3, 11)
    missed = make_application(name="미발송", contact_date=today)
    failed = make_application(name="실패", contact_date=today)
    make_notice(failed, status="failed", error_kind="TimeoutError")
    sent = make_application(name="발송 완료", contact_date=today)
    make_notice(sent, status="sent")
    scheduled = make_application(name="예정", contact_date=tomorrow)
    make_notice(scheduled)
    assert missed.pk

    assert names({"ordering": "mail"}) == ["예정", "발송 완료", "실패", "미발송"]
    assert names({"ordering": "-mail"}) == ["미발송", "실패", "발송 완료", "예정"]

"""담당자 전용 신청 API(docs/spec.md 7절, 8절)."""

from datetime import date

import pytest

from applications import selectors, services
from tests.factories import make_application, make_course, make_notice, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1/manage/applications/"
BULK_NOTICE = API + "notices/"

TODAY = date(2026, 3, 10)
YESTERDAY = date(2026, 3, 9)

ROW_KEYS = {
    "id",
    "course",
    "name",
    "email",
    "address",
    "contact_date",
    "status",
    "status_label",
    "notice_state",
    "notice_label",
    "notice_failure_tone",
    "created_at",
    "updated_at",
}


def detail(application_id) -> str:
    return f"{API}{application_id}/"


def notice(application_id) -> str:
    return f"{API}{application_id}/notice/"


def ids(response) -> list[int]:
    assert response.status_code == 200, response.content
    return [row["id"] for row in response.json()["results"]]


def every_request(client, application_id):
    """네 주소의 모든 메서드를 한 번씩 부른다."""
    json = "application/json"
    return [
        client.get(API),
        client.get(detail(application_id)),
        client.patch(detail(application_id), {"name": "바뀐 이름"}, content_type=json),
        client.delete(detail(application_id)),
        client.post(notice(application_id), {}, content_type=json),
        client.post(BULK_NOTICE, {"application_ids": [application_id]}, content_type=json),
    ]


def assert_untouched(application):
    current = selectors.get_application(application.pk)
    assert current.name == application.name
    assert not selectors.contact_notices_of(current).exists()


# 접근


def test_auth01_manage_api_rejects_anonymous_with_403(client):
    application = make_application(contact_date=YESTERDAY)

    for response in every_request(client, application.pk):
        assert response.status_code == 403
        assert response.json()["code"] == "forbidden"
    assert_untouched(application)


def test_auth01_manage_api_rejects_deactivated_staff(staff_client, staff):
    application = make_application(contact_date=YESTERDAY)
    assert staff_client.get(API).status_code == 200

    staff.is_active = False
    staff.save()

    for response in every_request(staff_client, application.pk):
        assert response.status_code == 403
        assert response.json()["code"] == "forbidden"
    assert_untouched(application)


# 목록


@pytest.fixture
def four_applications():
    course_a = make_course(slug="course-a", title="교육 A")
    course_b = make_course(slug="course-b", title="교육 B")
    return [
        make_application(
            course=course_a,
            name="김하나",
            email="hana@example.com",
            contact_date=date(2026, 3, 12),
        ),
        make_application(
            course=course_b,
            name="이두리",
            email="duri@example.com",
            contact_date=date(2026, 3, 15),
            status="reviewing",
        ),
        make_application(
            course=course_a,
            name="박세찌",
            email="sezzi@other.org",
            contact_date=date(2026, 3, 20),
            status="completed",
        ),
        # 날짜가 지났는데 안내 기록이 없다. 안내는 미발송이다.
        make_application(
            course=course_b, name="최네모", email="nemo@example.com", contact_date=YESTERDAY
        ),
    ]


def test_list_api_filters_by_every_parameter(staff_client, four_applications):
    a1, a2, a3, a4 = (application.pk for application in four_applications)

    def listed(query):
        return ids(staff_client.get(API + query))

    # 기본은 최근 접수 순이다.
    assert listed("") == [a4, a3, a2, a1]
    assert sorted(listed("?course=course-a")) == [a1, a3]
    assert listed("?status=reviewing") == [a2]
    # 날짜의 범위는 양 끝을 포함한다.
    assert sorted(listed("?contact_date_from=2026-03-15")) == [a2, a3]
    assert sorted(listed("?contact_date_to=2026-03-15")) == [a1, a2, a4]
    assert sorted(listed("?contact_date_from=2026-03-12&contact_date_to=2026-03-15")) == [a1, a2]
    assert listed("?q=하나") == [a1]
    assert listed("?q=OTHER.ORG") == [a3]
    assert listed("?ordering=created_at") == [a1, a2, a3, a4]
    assert listed("?ordering=contact_date") == [a4, a1, a2, a3]
    assert listed("?ordering=-contact_date") == [a3, a2, a1, a4]
    assert listed("?mail=missed") == [a4]
    assert listed("?mail=failed") == []
    assert listed("?course=course-b&status=received&q=nemo") == [a4]

    row = staff_client.get(API + "?status=reviewing").json()["results"][0]
    assert set(row) == ROW_KEYS
    assert row["course"] == {"slug": "course-b", "title": "교육 B"}
    assert row["name"] == "이두리"
    assert row["email"] == "duri@example.com"
    assert row["contact_date"] == "2026-03-15"
    assert row["status"] == "reviewing"
    assert row["status_label"] == "확인중"


@pytest.mark.parametrize(
    "parameter, value",
    [
        ("ordering", "name"),
        ("mail", "sent"),
        ("status", "canceled"),
        ("contact_date_from", "어제"),
    ],
)
def test_list_api_rejects_bad_ordering_and_mail_with_400(staff_client, parameter, value):
    make_application()

    response = staff_client.get(API, {parameter: value})

    assert response.status_code == 400
    assert list(response.json()["errors"]) == [parameter]


def test_list_api_pages_results_in_drf_shape(staff_client):
    course = make_course()
    for _ in range(21):
        make_application(course=course)
    make_application(course=course, status="reviewing")

    first = staff_client.get(API + "?status=received").json()
    assert set(first) == {"count", "next", "previous", "results"}
    assert first["count"] == 21
    assert len(first["results"]) == 20
    assert first["previous"] is None
    # 다음 페이지의 주소가 필터를 유지한다.
    assert "status=received" in first["next"]
    assert "page=2" in first["next"]

    second = staff_client.get(first["next"]).json()
    assert second["count"] == 21
    assert len(second["results"]) == 1
    assert second["next"] is None
    assert "status=received" in second["previous"]
    assert not {row["id"] for row in first["results"]} & {row["id"] for row in second["results"]}

    # 페이지 크기를 바꾸는 파라미터는 받지 않는다.
    assert len(staff_client.get(API + "?page_size=5").json()["results"]) == 20


@pytest.mark.parametrize("page", ["2", "0", "abc", "-1"])
def test_list_api_out_of_range_or_non_numeric_page_is_404(staff_client, page):
    make_application()

    response = staff_client.get(API, {"page": page})

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_list_api_without_results_returns_empty_first_page(staff_client):
    make_application(status="completed")

    for query in ("?status=reviewing", "?status=reviewing&page=1"):
        response = staff_client.get(API + query)
        assert response.status_code == 200
        assert response.json() == {"count": 0, "next": None, "previous": None, "results": []}


@pytest.fixture
def applications_in_every_notice_state(staff):
    """안내의 여섯 상태가 모두 있는 신청들. 값마다 번호를 모아 돌려준다."""
    course = make_course()
    future = date(2026, 3, 20)
    made: dict[str, list[int]] = {}

    def add(state, application, *notices):
        for fields in notices:
            make_notice(application, **fields)
        made.setdefault(state, []).append(application.pk)

    add("sent", make_application(course=course, contact_date=TODAY), {"status": "sent"})
    add("due_today", make_application(course=course, contact_date=TODAY), {"status": "pending"})
    add("scheduled", make_application(course=course, contact_date=future), {"status": "pending"})
    add(
        "failed",
        make_application(course=course, contact_date=TODAY),
        {"status": "failed", "error_kind": "SMTPRecipientsRefused"},
    )
    add(
        "failed",
        make_application(course=course, contact_date=YESTERDAY),
        {"kind": "manual", "status": "failed", "requested_by": staff, "error_kind": "TimeoutError"},
    )
    add("none", make_application(course=course, contact_date=future))
    add("none", make_application(course=course, contact_date=YESTERDAY, status="completed"))
    # 대기 기록이 날짜를 넘겼다.
    add("missed", make_application(course=course, contact_date=YESTERDAY), {"status": "pending"})
    # 기록이 아예 없다(당일에 완료에서 되돌린 신청).
    add("missed", make_application(course=course, contact_date=TODAY))
    # 취소된 기록은 없는 것과 같다.
    add("missed", make_application(course=course, contact_date=TODAY), {"status": "canceled"})
    return made


def test_mail06_list_api_mail_filter_matches_notice_state(
    staff_client, applications_in_every_notice_state
):
    made = applications_in_every_notice_state
    rows = staff_client.get(API).json()["results"]

    by_state: dict[str, list[int]] = {}
    for row in rows:
        by_state.setdefault(row["notice_state"], []).append(row["id"])
        assert row["notice_label"] == selectors.NOTICE_STATE_LABELS[row["notice_state"]]
    assert {state: sorted(found) for state, found in by_state.items()} == made

    # 필터의 결과는 그 값인 신청과 정확히 같다.
    for mail in ("missed", "failed"):
        filtered = staff_client.get(API, {"mail": mail}).json()["results"]
        assert sorted(row["id"] for row in filtered) == made[mail]
        assert {row["notice_state"] for row in filtered} == {mail}
    assert len(made["missed"]) == 3
    assert {row["notice_label"] for row in rows if row["notice_state"] == "missed"} == {"미발송"}


def test_mail06_list_api_reports_failure_tone(staff_client, staff):
    course = make_course()
    refused = make_application(course=course, contact_date=TODAY)
    make_notice(refused, status="failed", error_kind="SMTPRecipientsRefused")
    broken = make_application(course=course, contact_date=TODAY)
    make_notice(broken, status="failed", error_kind="SMTPServerDisconnected")
    # 실패한 뒤에 다시 보내 성공했다. 실패가 아니다.
    resent = make_application(course=course, contact_date=TODAY)
    make_notice(resent, status="failed", error_kind="SMTPRecipientsRefused")
    make_notice(resent, kind="manual", status="sent", requested_by=staff)
    plain = make_application(course=course)

    response = staff_client.get(API)
    tones = {
        row["id"]: (row["notice_state"], row["notice_failure_tone"])
        for row in response.json()["results"]
    }

    assert tones == {
        refused.pk: ("failed", "address"),
        broken.pk: ("failed", "error"),
        resent.pk: ("sent", None),
        plain.pk: ("none", None),
    }
    # 오류 종류의 원문은 내보내지 않는다.
    assert "SMTP" not in response.content.decode()
    assert "SMTP" not in staff_client.get(detail(refused.pk)).content.decode()


# 상세


def test_detail_api_has_status_logs_and_notices(staff_client, staff):
    application = make_application(contact_date=date(2026, 3, 20))
    make_notice(application)
    other = make_user(name="다른 담당자")
    services.update_application(
        application_id=application.pk,
        actor=other,
        changes={"status": "reviewing"},
        note="전화로 확인함",
    )
    services.request_manual_notice(application_id=application.pk, actor=staff)

    response = staff_client.get(detail(application.pk))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == ROW_KEYS | {"status_logs", "contact_notices"}
    assert body["id"] == application.pk
    assert body["status"] == "reviewing"
    assert body["notice_state"] == "due_today"
    assert body["notice_label"] == "오늘 발송 예정"

    assert len(body["status_logs"]) == 1
    log = body["status_logs"][0]
    assert set(log) == {"from_status", "to_status", "changed_by", "note", "created_at"}
    assert (log["from_status"], log["to_status"]) == ("received", "reviewing")
    assert log["changed_by"] == "다른 담당자"
    assert log["note"] == "전화로 확인함"

    # 최근 것이 먼저다. 수동 요청이 자동 예약을 취소했다.
    manual, auto = body["contact_notices"]
    assert set(manual) == {
        "kind",
        "status",
        "target_date",
        "requested_by",
        "attempts",
        "sent_at",
        "failure_tone",
        "created_at",
    }
    assert (manual["kind"], manual["status"], manual["requested_by"]) == (
        "manual",
        "pending",
        staff.name,
    )
    assert manual["target_date"] == "2026-03-20"
    assert (auto["kind"], auto["status"], auto["requested_by"]) == ("auto", "canceled", None)
    assert manual["failure_tone"] is None


def test_detail_api_reports_failure_tone_of_each_notice(staff_client, staff):
    application = make_application(contact_date=TODAY)
    make_notice(application, status="failed", error_kind="SMTPRecipientsRefused", attempts=3)
    make_notice(
        application, kind="manual", status="failed", requested_by=staff, error_kind="TimeoutError"
    )

    body = staff_client.get(detail(application.pk)).json()

    assert [entry["failure_tone"] for entry in body["contact_notices"]] == ["error", "address"]
    assert body["contact_notices"][1]["attempts"] == 3
    assert body["notice_failure_tone"] == "error"


def test_data01_detail_api_of_deleted_application_is_404(staff_client, staff):
    application = make_application()
    services.delete_application(application_id=application.pk, actor=staff)

    response = staff_client.get(detail(application.pk))

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"

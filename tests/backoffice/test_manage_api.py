"""담당자 전용 신청 API(docs/spec.md 7절, 8절)."""

from datetime import date

import pytest
from kombu.exceptions import OperationalError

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
    "is_closed",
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
    # 날짜가 지난 접수 상태의 신청은 미처리로 보인다. 접수의 조건에는 나오지 않는다(APP-10).
    assert listed("?course=course-b&status=closed&q=nemo") == [a4]
    assert listed("?course=course-b&status=received&q=nemo") == []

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


@pytest.mark.parametrize("parameter", ["q", "course"])
def test_list_api_rejects_nul_character_with_400_not_500(staff_client, parameter):
    make_application()

    response = staff_client.get(API, {parameter: "가\x00나"})

    assert response.status_code == 400
    assert response.json() == {"errors": {parameter: [selectors.MSG_BAD_TEXT]}}


# "last"도 숫자가 아닌 값이다. DRF의 기본값은 마지막 페이지로 답하지만 여기서는 받지 않는다.
@pytest.mark.parametrize("page", ["2", "0", "abc", "-1", "last"])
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


# 수정


def patch(client, application_id, body):
    return client.patch(detail(application_id), body, content_type="application/json")


def post(client, url, body=None):
    return client.post(url, body or {}, content_type="application/json")


def test_patch_updates_fields_and_returns_detail(staff_client):
    application = make_application(contact_date=date(2026, 3, 20))

    response = patch(
        staff_client,
        application.pk,
        {
            "name": "새 이름",
            "email": "New@Example.com",
            "address": "부산시 어딘가",
            "contact_date": "2026-03-25",
            # 지금과 같은 상태가 함께 실려 와도 거부하지 않고 이력도 만들지 않는다.
            "status": "received",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == ROW_KEYS | {"status_logs", "contact_notices"}
    assert body["name"] == "새 이름"
    assert body["email"] == "new@example.com"
    assert body["address"] == "부산시 어딘가"
    assert body["contact_date"] == "2026-03-25"
    assert body["status_logs"] == []
    # 응답은 고친 뒤의 값이다. 예약이 새 날짜로 옮겨졌다.
    assert body["notice_state"] == "scheduled"

    saved = selectors.get_application(application.pk)
    assert (saved.name, saved.email, saved.contact_date) == (
        "새 이름",
        "new@example.com",
        date(2026, 3, 25),
    )


def test_patch_status_creates_log_with_actor_and_note(staff_client, staff):
    application = make_application()

    response = patch(staff_client, application.pk, {"status": "completed", "note": "교육 수료"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["status_label"] == "완료"
    assert len(body["status_logs"]) == 1
    log = body["status_logs"][0]
    assert (log["from_status"], log["to_status"]) == ("received", "completed")
    assert log["changed_by"] == staff.name
    assert log["note"] == "교육 수료"
    saved_log = selectors.status_logs_of(selectors.get_application(application.pk)).get()
    assert saved_log.changed_by == staff


def test_patch_changes_only_given_fields_and_leaves_status_and_logs(staff_client, staff):
    # 화면을 연 뒤 다른 담당자가 상태를 바꿨다. 주소만 고치는 요청은 상태를 건드리지 않는다.
    application = make_application(
        name="김하나", address="서울시 어딘가", contact_date=date(2026, 3, 20)
    )
    other = make_user(email="other@example.com", name="다른 담당자")
    services.update_application(
        application_id=application.pk,
        actor=other,
        changes={"status": "completed"},
        note="먼저 바꿈",
    )

    response = patch(staff_client, application.pk, {"address": "부산시 어딘가"})

    assert response.status_code == 200
    body = response.json()
    assert body["address"] == "부산시 어딘가"
    assert body["status"] == "completed"
    assert (body["name"], body["contact_date"]) == ("김하나", "2026-03-20")
    assert [(log["to_status"], log["changed_by"]) for log in body["status_logs"]] == [
        ("completed", "다른 담당자")
    ]
    saved = selectors.get_application(application.pk)
    assert (saved.status, saved.address, saved.email) == (
        "completed",
        "부산시 어딘가",
        application.email,
    )
    assert selectors.status_logs_of(saved).count() == 1


@pytest.mark.parametrize("field", ["course", "consented_at", "id", "created_at"])
def test_patch_rejects_unknown_field_such_as_course(staff_client, field):
    application = make_application(name="원래 이름")

    response = patch(staff_client, application.pk, {field: "other-course", "name": "새 이름"})

    assert response.status_code == 400
    assert list(response.json()["errors"]) == [field]
    assert selectors.get_application(application.pk).name == "원래 이름"


@pytest.mark.parametrize(
    "field, value",
    [
        ("name", ""),
        ("name", "가" * 101),
        ("email", "not-an-email"),
        ("address", "가" * 256),
        ("contact_date", "내일"),
        ("status", "canceled"),
        ("note", "가" * 501),
    ],
)
def test_patch_rejects_bad_format_on_that_field(staff_client, field, value):
    application = make_application()

    response = patch(staff_client, application.pk, {field: value})

    assert response.status_code == 400
    errors = response.json()["errors"]
    assert list(errors) == [field]
    assert all(isinstance(message, str) for message in errors[field])


def test_patch_reports_service_errors_by_field(staff_client):
    course = make_course()
    make_application(course=course, email="taken@example.com")
    application = make_application(course=course, email="mine@example.com")

    response = patch(staff_client, application.pk, {"email": "Taken@example.com"})
    assert response.status_code == 400
    assert response.json() == {"errors": {"email": [services.MSG_DUPLICATE_EMAIL]}}

    # 오늘과 과거의 날짜는 받지 않는다.
    response = patch(staff_client, application.pk, {"contact_date": "2026-03-10"})
    assert response.status_code == 400
    assert response.json() == {"errors": {"contact_date": [services.MSG_CONTACT_DATE_TOO_EARLY]}}

    assert selectors.get_application(application.pk).email == "mine@example.com"


# 삭제


def test_data01_delete_returns_204_and_removes_row(staff_client, staff):
    from applications.models import ApplicationStatusLog, ContactNotice

    application = make_application()
    make_notice(application)
    services.update_application(
        application_id=application.pk, actor=staff, changes={"status": "reviewing"}
    )
    other = make_application()

    response = staff_client.delete(detail(application.pk))

    assert response.status_code == 204
    assert response.content == b""
    assert ids(staff_client.get(API)) == [other.pk]
    assert not ApplicationStatusLog.objects.filter(application_id=application.pk).exists()
    assert not ContactNotice.objects.filter(application_id=application.pk).exists()


def test_data01_deleted_number_is_404_for_get_patch_delete_notice(staff_client):
    application = make_application(contact_date=YESTERDAY)
    assert staff_client.delete(detail(application.pk)).status_code == 204

    responses = [
        staff_client.get(detail(application.pk)),
        patch(staff_client, application.pk, {"name": "새 이름"}),
        staff_client.delete(detail(application.pk)),
        post(staff_client, notice(application.pk)),
    ]

    for response in responses:
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"
    # 여러 건 발송은 없는 번호를 건너뛴다.
    response = post(staff_client, BULK_NOTICE, {"application_ids": [application.pk]})
    assert response.json() == {"requested": 0, "skipped": 1}


# 수동 발송


def test_mail07_notice_request_returns_202_and_records_actor(staff_client, staff):
    application = make_application(contact_date=YESTERDAY, status="completed")

    response = post(staff_client, notice(application.pk))

    assert response.status_code == 202
    assert response.json() == {"notice_state": "due_today", "notice_label": "오늘 발송 예정"}
    record = selectors.contact_notices_of(application).get()
    assert (record.kind, record.status, record.requested_by) == ("manual", "pending", staff)
    # 메일이 나가도, 요청해도 신청의 상태는 바뀌지 않는다.
    assert selectors.get_application(application.pk).status == "completed"


def test_mail07_notice_request_conflicts_are_409_with_code(staff_client, staff):
    course = make_course()

    pending = make_application(course=course, contact_date=TODAY)
    assert post(staff_client, notice(pending.pk)).status_code == 202

    sent = make_application(course=course, contact_date=TODAY)
    make_notice(sent, status="sent")

    limited = make_application(course=course, contact_date=TODAY)
    for _ in range(3):
        make_notice(limited, kind="manual", status="failed", requested_by=staff)

    cases = [
        (pending, {}, "notice_pending"),
        (sent, {}, "notice_already_sent"),
        (sent, {"confirm_resend": False}, "notice_already_sent"),
        (limited, {}, "notice_limit"),
    ]
    for application, body, code in cases:
        before = selectors.contact_notices_of(application).count()
        response = post(staff_client, notice(application.pk), body)
        assert response.status_code == 409, code
        assert response.json()["code"] == code
        assert response.json()["message"]
        assert selectors.contact_notices_of(application).count() == before


def test_mail07_confirm_resend_passes_already_sent(staff_client, staff):
    application = make_application(contact_date=TODAY)
    make_notice(application, status="sent")

    response = post(staff_client, notice(application.pk), {"confirm_resend": True})

    assert response.status_code == 202
    newest = selectors.contact_notices_of(application).first()
    assert (newest.kind, newest.status, newest.requested_by) == ("manual", "pending", staff)


def test_notice_request_rejects_non_boolean_confirm(staff_client):
    application = make_application(contact_date=TODAY)

    response = post(staff_client, notice(application.pk), {"confirm_resend": "글쎄"})

    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["confirm_resend"]
    assert not selectors.contact_notices_of(application).exists()


def test_mail07_bulk_notice_returns_requested_and_skipped(staff_client, staff):
    course = make_course()
    missed = make_application(course=course, contact_date=YESTERDAY)
    failed = make_application(course=course, contact_date=TODAY)
    make_notice(failed, status="failed", error_kind="TimeoutError")
    sent = make_application(course=course, contact_date=TODAY)
    make_notice(sent, status="sent")
    scheduled = make_application(course=course, contact_date=date(2026, 3, 20))
    make_notice(scheduled)

    response = post(
        staff_client,
        BULK_NOTICE,
        {"application_ids": [missed.pk, failed.pk, sent.pk, scheduled.pk, 999_999]},
    )

    assert response.status_code == 202
    assert response.json() == {"requested": 2, "skipped": 3}
    for application in (missed, failed):
        newest = selectors.contact_notices_of(application).first()
        assert (newest.kind, newest.status, newest.requested_by) == ("manual", "pending", staff)
    for application in (sent, scheduled):
        assert not selectors.contact_notices_of(application).filter(kind="manual").exists()


def test_mail07_bulk_notice_over_limit_is_400_on_application_ids(staff_client):
    application = make_application(contact_date=YESTERDAY)

    # 100건의 업무 한도는 서비스가 본다.
    response = post(
        staff_client, BULK_NOTICE, {"application_ids": [application.pk, *range(900_000, 900_100)]}
    )
    assert response.status_code == 400
    assert response.json() == {
        "errors": {"application_ids": [services.MSG_BULK_LIMIT.format(limit=100)]}
    }

    # 본문의 크기는 시리얼라이저가 제한한다.
    response = post(staff_client, BULK_NOTICE, {"application_ids": list(range(1, 1002))})
    assert response.status_code == 400
    assert list(response.json()["errors"]) == ["application_ids"]

    assert not selectors.contact_notices_of(application).exists()


@pytest.mark.parametrize(
    "body",
    [
        {"application_ids": []},
        {},
        {"application_ids": ["abc"]},
        {"application_ids": [1, None]},
        {"application_ids": [0]},
        {"application_ids": "1,2"},
        {"application_ids": {"1": 2}},
    ],
)
def test_bulk_notice_rejects_empty_or_non_integer_ids(staff_client, body):
    response = post(staff_client, BULK_NOTICE, body)

    assert response.status_code == 400
    errors = response.json()["errors"]
    assert list(errors) == ["application_ids"]
    # 다른 400과 같은 모양이다. 입력란 이름별 문구의 목록.
    assert errors["application_ids"]
    assert all(isinstance(message, str) for message in errors["application_ids"])


# CSRF


def csrf_checking_client(staff):
    """CSRF를 검사하는 클라이언트와 그 토큰. 로그인한 담당자다."""
    from django.test import Client

    client = Client(enforce_csrf_checks=True)
    client.get("/manage/login/")
    token = client.cookies["csrftoken"].value
    client.force_login(staff)
    return client, token


def write_requests(application_id):
    """쓰기 요청 넷. (이름, 메서드, 주소, 본문)"""
    return {
        "patch": ("patch", detail(application_id), {"name": "새 이름"}),
        "delete": ("delete", detail(application_id), None),
        "notice": ("post", notice(application_id), {}),
        "bulk_notice": ("post", BULK_NOTICE, {"application_ids": [application_id]}),
    }


WRITES = ["patch", "delete", "notice", "bulk_notice"]


@pytest.mark.parametrize("write", WRITES)
def test_write_api_without_csrf_token_is_403_and_changes_nothing(staff, write):
    application = make_application(name="원래 이름", contact_date=YESTERDAY)
    client, _token = csrf_checking_client(staff)
    method, url, body = write_requests(application.pk)[write]

    response = getattr(client, method)(url, body, content_type="application/json")

    assert response.status_code == 403
    assert set(response.json()) == {"code", "message"}
    assert_untouched(application)


@pytest.mark.parametrize("write", WRITES)
def test_write_api_without_csrf_token_has_csrf_failed_code(staff, write):
    application = make_application(contact_date=YESTERDAY)
    client, _token = csrf_checking_client(staff)
    method, url, body = write_requests(application.pk)[write]

    response = getattr(client, method)(url, body, content_type="application/json")

    assert response.json()["code"] == "csrf_failed"


@pytest.mark.parametrize("write", WRITES)
def test_write_api_with_csrf_token_passes(staff, write):
    # 수정은 미처리가 되지 않은 신청에만 된다(APP-10). 안내는 날짜가 지난 미발송 신청에 보낸다.
    contact_date = TODAY if write == "patch" else YESTERDAY
    application = make_application(name="원래 이름", contact_date=contact_date)
    client, token = csrf_checking_client(staff)
    method, url, body = write_requests(application.pk)[write]

    response = getattr(client, method)(
        url, body, content_type="application/json", headers={"X-CSRFToken": token}
    )

    assert response.status_code in (200, 202, 204)


def test_app07_patch_rejects_non_ascii_email(staff_client):
    application = make_application()

    response = patch(staff_client, application.pk, {"email": "hong@한글.kr"})

    assert response.status_code == 400
    assert response.json() == {"errors": {"email": ["영문 이메일 주소를 입력해 주세요."]}}


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("홍길동\n당첨 안내", "이름에는 글자와 띄어쓰기, 그리고 - ' · . 만 쓸 수 있습니다."),
        ("당첨 http://evil.example", "이름에는 글자와 띄어쓰기, 그리고 - ' · . 만 쓸 수 있습니다."),
        ("evil.example 확인", "이름의 마침표 뒤에는 한 칸을 띄워 주세요."),
    ],
)
def test_app08_patch_rejects_names_outside_the_allowed_characters(staff_client, value, message):
    application = make_application()

    response = patch(staff_client, application.pk, {"name": value})

    assert response.status_code == 400
    assert response.json() == {"errors": {"name": [message]}}


# 수동 발송은 누르는 즉시 큐에 넣는다. 정기 실행은 안전망이다.

SEND_TASK = "applications.send_contact_notice"


def test_mail07_notice_request_queues_the_send_right_away(staff_client, queued_tasks):
    application = make_application(contact_date=YESTERDAY)

    response = post(staff_client, notice(application.pk))

    assert response.status_code == 202
    record = selectors.contact_notices_of(application).get()
    # 인자는 기록의 번호뿐이다.
    assert queued_tasks == [(SEND_TASK, (record.pk,), {})]


def test_mail07_notice_request_succeeds_when_queue_is_down(staff_client, monkeypatch, caplog):
    def fail(self, args=None, kwargs=None, **options):
        raise OperationalError("redis://secret-host:6379 연결 실패")

    monkeypatch.setattr("celery.app.task.Task.apply_async", fail)
    application = make_application(contact_date=YESTERDAY)

    response = post(staff_client, notice(application.pk))

    # 요청은 성공하고 기록은 대기로 남는다. 다음 정기 실행이 집어서 보낸다.
    assert response.status_code == 202
    record = selectors.contact_notices_of(application).get()
    assert record.status == "pending"
    assert record in selectors.contact_notices_due_for_sending()
    text = " ".join(message.getMessage() for message in caplog.records)
    assert "OperationalError" in text
    assert "secret-host" not in text


def test_mail07_rejected_notice_request_queues_nothing(staff_client, staff, queued_tasks):
    application = make_application(contact_date=YESTERDAY)
    make_notice(application, kind="manual", requested_by=staff)

    response = post(staff_client, notice(application.pk))

    assert response.status_code == 409
    assert queued_tasks == []


def test_mail07_bulk_notice_queues_each_requested_send(staff_client, queued_tasks):
    missed = make_application(contact_date=YESTERDAY)
    other = make_application(contact_date=YESTERDAY)
    scheduled = make_application(contact_date=date(2026, 3, 20))
    make_notice(scheduled)

    response = post(
        staff_client, BULK_NOTICE, {"application_ids": [missed.pk, other.pk, scheduled.pk]}
    )

    assert response.json() == {"requested": 2, "skipped": 1}
    expected = [selectors.contact_notices_of(item).get().pk for item in (missed, other)]
    assert queued_tasks == [(SEND_TASK, (pk,), {}) for pk in expected]


# 미처리 신청(APP-10)


def test_app10_patch_on_closed_application_is_409_with_code(staff_client):
    application = make_application(contact_date=YESTERDAY, name="그대로")

    response = patch(staff_client, application.pk, {"name": "바뀜", "status": "completed"})

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "application_closed"
    assert "미처리" in body["message"]
    current = selectors.get_application(application.pk)
    assert (current.name, current.status) == ("그대로", "received")


def test_app10_reopening_completed_application_after_its_date_is_409(staff_client):
    application = make_application(contact_date=YESTERDAY, status="completed")

    response = patch(staff_client, application.pk, {"status": "received"})

    assert response.status_code == 409
    assert response.json() == {
        "code": "contact_date_passed",
        "message": "연락 가능 날짜가 지난 신청은 날짜와 상태를 고칠 수 없습니다.",
    }


def test_app10_closed_application_can_still_be_deleted_and_noticed(staff_client, queued_tasks):
    application = make_application(contact_date=YESTERDAY)
    other = make_application(contact_date=YESTERDAY)

    assert post(staff_client, notice(application.pk)).status_code == 202
    bulk = post(staff_client, BULK_NOTICE, {"application_ids": [other.pk]})
    assert bulk.json() == {"requested": 1, "skipped": 0}
    assert len(queued_tasks) == 2

    assert staff_client.delete(detail(application.pk)).status_code == 204
    assert staff_client.get(detail(application.pk)).status_code == 404


def test_app10_api_rows_say_closed_and_keep_stored_status(staff_client):
    closed = make_application(contact_date=YESTERDAY, status="reviewing")
    active = make_application(contact_date=TODAY, status="reviewing")

    rows = {row["id"]: row for row in staff_client.get(API).json()["results"]}

    assert (rows[closed.pk]["status"], rows[closed.pk]["is_closed"]) == ("reviewing", True)
    assert rows[closed.pk]["status_label"] == "미처리"
    assert (rows[active.pk]["is_closed"], rows[active.pk]["status_label"]) == (False, "확인중")
    assert staff_client.get(detail(closed.pk)).json()["is_closed"] is True


def test_app10_list_api_filters_by_shown_status(staff_client):
    closed = make_application(contact_date=YESTERDAY, status="reviewing")
    active = make_application(contact_date=TODAY, status="reviewing")

    assert ids(staff_client.get(API, {"status": "closed"})) == [closed.pk]
    assert ids(staff_client.get(API, {"status": "reviewing"})) == [active.pk]


def test_app01_patch_reports_active_duplicate_on_the_changed_field(staff_client):
    course = make_course()
    make_application(course=course, email="taken@example.com", contact_date=date(2026, 3, 20))
    done = make_application(
        course=course, email="taken@example.com", contact_date=date(2026, 3, 25), status="completed"
    )

    response = patch(staff_client, done.pk, {"status": "received"})

    assert response.status_code == 400
    assert response.json() == {"errors": {"status": ["이미 이 교육에 진행 중인 신청이 있습니다."]}}

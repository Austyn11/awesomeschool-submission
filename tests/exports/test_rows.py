import pytest

from applications import selectors
from exports import services
from tests.factories import kst, make_application, make_course, make_notice

pytestmark = pytest.mark.django_db


def rows_of(**filters):
    return list(services.export_rows(selectors.list_applications(filters)))


def guarded_rows_of(**filters):
    return [services.guard_row(row) for row in rows_of(**filters)]


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "\t", "\n", "\r"])
def test_export02_values_starting_with_formula_characters_are_guarded(prefix):
    name = f"{prefix}HYPERLINK(1)"
    address = f"{prefix}cmd|' /C calc'!A0"
    make_application(name=name, address=address)

    (row,) = guarded_rows_of()

    assert row[2] == "'" + name
    assert row[4] == "'" + address


def test_export02_course_title_and_email_are_guarded_too():
    make_application(course=make_course(title="=SUM(A1)"), email="+a@example.com")

    (row,) = guarded_rows_of()

    assert row[1] == "'=SUM(A1)"
    assert row[3] == "'+a@example.com"


def test_export02_plain_values_are_unchanged():
    make_application(name="홍길동", address="서울시 a=b, 1-2 @home", email="hong@example.com")

    (row,) = guarded_rows_of()

    assert row[2] == "홍길동"
    assert row[3] == "hong@example.com"
    assert row[4] == "서울시 a=b, 1-2 @home"
    assert services.guard_formula("") == ""


def test_rows_have_nine_columns_in_documented_order():
    assert services.COLUMNS == (
        "신청 번호",
        "교육",
        "이름",
        "이메일",
        "주소",
        "연락 가능 날짜",
        "상태",
        "안내",
        "접수 시각",
    )
    application = make_application(
        course=make_course(title="파이썬 입문"),
        name="홍길동",
        email="hong@example.com",
        address="서울시 중구",
        contact_date=kst(2026, 3, 20).date(),
    )

    (row,) = rows_of()

    assert row == [
        str(application.pk),
        "파이썬 입문",
        "홍길동",
        "hong@example.com",
        "서울시 중구",
        "2026-03-20",
        "접수",
        "",
        "2026-03-10 12:00",
    ]
    assert all(isinstance(value, str) for value in row)


def test_rows_use_notice_label_and_status_label():
    sent = make_application(status="completed")
    make_notice(sent, status="sent")
    missed = make_application(status="reviewing", contact_date=kst(2026, 3, 1).date())

    by_id = {row[0]: row for row in rows_of()}

    assert by_id[str(sent.pk)][6:8] == ["완료", "발송 완료"]
    # 완료되지 않은 채 날짜가 지난 신청의 상태 열은 "종료"다(APP-10).
    assert by_id[str(missed.pk)][6:8] == ["종료", "미발송"]


def test_app10_status_column_says_closed_only_for_closed_applications():
    # 오늘은 2026-03-10이다.
    today = make_application(status="reviewing", contact_date=kst(2026, 3, 10).date())
    closed = make_application(status="received", contact_date=kst(2026, 3, 9).date())
    done = make_application(status="completed", contact_date=kst(2026, 3, 9).date())

    by_id = {row[0]: row[6] for row in rows_of()}

    assert by_id == {str(today.pk): "확인중", str(closed.pk): "종료", str(done.pk): "완료"}
    assert [row[6] for row in rows_of(status="closed")] == ["종료"]


def test_rows_use_seoul_time_for_created_at(frozen_today):
    # UTC로는 3월 10일 15:30, 한국 시간으로는 3월 11일 00:30
    frozen_today.move_to(kst(2026, 3, 11, 0, 30))
    make_application()

    (row,) = rows_of()

    assert row[8] == "2026-03-11 00:30"


def test_export02_rows_themselves_are_not_guarded():
    # 수식 방지는 출력 형식의 일이다. CSV는 작은따옴표를 붙이고 Sheets는 문자열 값으로 쓴다.
    make_application(name="=1+1")

    (row,) = rows_of()

    assert row[2] == "=1+1"

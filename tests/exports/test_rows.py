import pytest

from applications import selectors
from exports import services
from tests.factories import kst, make_application, make_closed_course, make_course, make_notice

pytestmark = pytest.mark.django_db


def rows_of(**filters):
    return list(services.export_rows(selectors.list_applications(filters)))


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
        # 안내 기록이 없는 신청이다. 보낼 예약이 없어 미발송이다. 빈칸은 없다.
        "미발송",
        "2026-03-10 12:00",
    ]
    assert all(isinstance(value, str) for value in row)


def test_rows_use_notice_label_and_status_label():
    sent = make_application(status="completed")
    make_notice(sent, status="sent")
    missed = make_application(
        course=make_closed_course(), status="reviewing", contact_date=kst(2026, 3, 1).date()
    )

    by_id = {row[0]: row for row in rows_of()}

    assert by_id[str(sent.pk)][6:8] == ["완료", "발송 완료"]
    # 완료되지 않은 채 모집 마감일이 지난 신청의 상태 열은 "미처리"다(APP-10).
    assert by_id[str(missed.pk)][6:8] == ["미처리", "미발송"]


def test_app10_status_column_says_closed_only_for_closed_applications():
    # 오늘은 2026-03-10이다.
    # 연락 가능 날짜가 지났어도 모집 마감일 전이면 저장된 상태 그대로다.
    overdue = make_application(status="reviewing", contact_date=kst(2026, 3, 9).date())
    closed = make_application(
        course=make_closed_course(), status="received", contact_date=kst(2026, 3, 1).date()
    )
    done = make_application(
        course=make_closed_course(), status="completed", contact_date=kst(2026, 3, 1).date()
    )

    by_id = {row[0]: row[6] for row in rows_of()}

    assert by_id == {str(overdue.pk): "확인중", str(closed.pk): "미처리", str(done.pk): "완료"}
    assert [row[6] for row in rows_of(status="closed")] == ["미처리"]


def test_rows_use_seoul_time_for_created_at(frozen_today):
    # UTC로는 3월 10일 15:30, 한국 시간으로는 3월 11일 00:30
    frozen_today.move_to(kst(2026, 3, 11, 0, 30))
    make_application()

    (row,) = rows_of()

    assert row[8] == "2026-03-11 00:30"


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@"])
def test_export02_rows_keep_values_as_stored(prefix):
    # 값 앞에 작은따옴표 같은 것을 붙이지 않는다. 붙이면 시트에 그대로 보인다.
    # 수식으로 읽히지 않게 하는 일은 시트에 쓰는 쪽이 한다(test_sheets의 stringValue).
    name = f"{prefix}HYPERLINK(1)"
    make_application(name=name, address=f"{prefix}82 서울시")

    (row,) = rows_of()

    assert row[2] == name
    assert row[4] == f"{prefix}82 서울시"

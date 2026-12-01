"""안내의 상태를 확인하는 표(docs/spec.md 8절 "안내의 상태"). 오늘은 2026-03-10이다.

줄마다 (이름, 신청의 상태, 연락 가능 날짜의 일, 안내 기록들, 기대하는 값)이다.
안내 기록은 (구분, 상태, 기준 날짜의 일)이다. 값과 필터를 이 표 하나로 함께 확인한다.
"""

from datetime import date

from tests.factories import make_application, make_notice

NOTICE_CASES = [
    ("자동 발송 완료", "received", 10, [("auto", "sent", 10)], "sent"),
    (
        "실패 뒤 수동 발송 완료",
        "received",
        9,
        [("auto", "failed", 9), ("manual", "sent", 9)],
        "sent",
    ),
    (
        "발송 완료 뒤 다시 보내는 중",
        "received",
        10,
        [("auto", "sent", 10), ("manual", "pending", 10)],
        "sent",
    ),
    ("수동 대기", "completed", 9, [("manual", "pending", 9)], "scheduled"),
    (
        "실패 뒤 다시 보내는 중",
        "received",
        10,
        [("auto", "failed", 10), ("manual", "pending", 10)],
        "scheduled",
    ),
    ("오늘의 자동 대기", "received", 10, [("auto", "pending", 10)], "scheduled"),
    ("내일의 자동 대기", "reviewing", 11, [("auto", "pending", 11)], "scheduled"),
    ("자동 실패", "received", 10, [("auto", "failed", 10)], "failed"),
    (
        "수동 실패",
        "received",
        9,
        [("auto", "canceled", 9), ("manual", "failed", 9)],
        "failed",
    ),
    ("완료된 신청의 실패", "completed", 9, [("auto", "failed", 9)], "failed"),
    (
        "날짜가 오기 전의 수동 실패",
        "received",
        12,
        [("auto", "canceled", 12), ("manual", "failed", 12)],
        "failed",
    ),
    # 미발송: 보낼 예약이 없어 나가지 않았다. 담당자의 조작에서 온다.
    ("날짜가 지난 완료 신청", "completed", 9, [("auto", "canceled", 9)], "missed"),
    ("날짜 전에 완료로 바꿈", "completed", 12, [("auto", "canceled", 12)], "missed"),
    ("날짜 전인데 예약이 없음", "received", 12, [("auto", "canceled", 12)], "missed"),
    # 실패: 보냈어야 하는데 시스템 문제로 나가지 않았다. 시도조차 못 한 것도 든다.
    ("대기 기록이 날짜를 넘김", "received", 9, [("auto", "pending", 9)], "failed"),
    ("당일에 되돌려 예약이 없음", "received", 10, [("auto", "canceled", 10)], "missed"),
    ("기록이 아예 없음", "received", 8, [], "missed"),
    (
        "다른 날짜의 발송 완료만 있음",
        "received",
        12,
        [("auto", "sent", 5), ("auto", "pending", 12)],
        "scheduled",
    ),
    ("다른 날짜의 실패만 있음", "received", 9, [("auto", "failed", 5)], "missed"),
]

CASE_IDS = [case[0] for case in NOTICE_CASES]


def build_case(case, staff):
    """표의 한 줄을 DB에 만들고 신청을 돌려준다."""
    _, status, contact_day, notices, _ = case
    application = make_application(contact_date=date(2026, 3, contact_day), status=status)
    for kind, notice_status, day in notices:
        make_notice(
            application,
            kind=kind,
            status=notice_status,
            target_date=date(2026, 3, day),
            requested_by=staff if kind == "manual" else None,
            error_kind="SMTPRecipientsRefused" if notice_status == "failed" else "",
        )
    return application

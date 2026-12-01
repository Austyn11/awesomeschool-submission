"""안내 발송의 작업.

작업의 이름은 명시한다: applications.dispatch_contact_notices(정기 작업),
applications.send_contact_notice(한 건의 발송).

- 인자는 기록의 번호뿐이다. 받는 주소와 내용은 보내는 순간의 신청에서 읽는다.
- 예외를 밖으로 내보내지 않는다. 결과에는 건수와 예외의 이름만 싣는다(docs/spec.md 9절).
- Celery의 재시도와 예약 실행(eta)을 쓰지 않는다. 다시 집는 것은 다음 정기 실행이다.
- 큐에 넣는 길은 둘이다. 정기 작업이 지금 보낼 기록을 넣고, 수동 요청은 뷰가 저장이
  확정된 뒤에 바로 넣는다. 같은 기록이 두 길로 들어와도 발송 함수가 한 통만 보낸다.
"""

import logging
from collections.abc import Iterable

from celery import shared_task

from . import mailing, selectors

logger = logging.getLogger(__name__)

# 정기 작업의 주기(10분)와 같다. 다음 실행이 다시 넣으므로 그보다 오래된 작업은 버린다.
QUEUED_TASK_EXPIRES_SECONDS = 600


@shared_task(name="applications.send_contact_notice")
def send_contact_notice(notice_id: int) -> str:
    """안내 한 건을 보내고 결과를 돌려준다. 같은 번호로 여러 번 실행해도 메일은 한 통이다."""
    return mailing.send_contact_notice(notice_id)


def enqueue_contact_notices(notice_ids: Iterable[int]) -> int:
    """기록마다 발송 작업을 큐에 넣고 넣은 수를 돌려준다. 예외를 내보내지 않는다.

    수동 요청을 받은 뷰가 서비스가 끝난 뒤(저장이 확정된 뒤)에 부른다. 담당자가 누르면
    정기 실행을 기다리지 않고 바로 나간다. 큐에 넣지 못해도(Redis가 멈춘 경우) 요청은
    성공이다. 기록이 대기로 남아 있어 다음 정기 실행이 넣는다.

    서비스 안에서 부르지 않는다. 트랜잭션이 끝나기 전에 넣으면 워커가 아직 없는 기록을
    찾거나, 취소된 저장의 작업이 큐에 남는다.
    """
    queued = 0
    try:
        for notice_id in notice_ids:
            send_contact_notice.apply_async(args=[notice_id], expires=QUEUED_TASK_EXPIRES_SECONDS)
            queued += 1
    except Exception as exc:  # noqa: BLE001 - 예외의 문구를 로그에 싣지 않는다
        logger.error(
            "안내 발송 바로 넣기 오류: queued=%s error=%s", queued, mailing.error_kind_of(exc)
        )
    return queued


@shared_task(name="applications.dispatch_contact_notices")
def dispatch_contact_notices() -> dict:
    """지금 보낼 기록을 조회해 한 건씩 발송 작업에 넘긴다.

    큐에 넣다 실패하면 거기서 멈춘다. 넣지 못한 기록은 대기로 남아 다음 실행이 넣는다.
    """
    queued = 0
    try:
        notice_ids = list(selectors.contact_notices_due_for_sending().values_list("pk", flat=True))
        for notice_id in notice_ids:
            send_contact_notice.apply_async(args=[notice_id], expires=QUEUED_TASK_EXPIRES_SECONDS)
            queued += 1
    except Exception as exc:  # noqa: BLE001 - 예외의 문구를 결과와 로그에 싣지 않는다
        error_kind = mailing.error_kind_of(exc)
        logger.error("안내 발송 넘기기 오류: queued=%s error=%s", queued, error_kind)
        return {"queued": queued, "error": error_kind}
    logger.info("안내 발송 넘기기: queued=%s", queued)
    return {"queued": queued}

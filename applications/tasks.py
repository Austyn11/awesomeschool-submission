"""안내 발송의 작업.

작업의 이름은 명시한다: applications.dispatch_contact_notices(정기 작업),
applications.send_contact_notice(한 건의 발송).

- 인자는 기록의 번호뿐이다. 받는 주소와 내용은 보내는 순간의 신청에서 읽는다.
- 예외를 밖으로 내보내지 않는다. 결과에는 건수와 예외의 이름만 싣는다(docs/spec.md 9절).
- Celery의 재시도와 예약 실행(eta)을 쓰지 않는다. 다시 집는 것은 다음 정기 실행이다.
"""

import logging

from celery import shared_task

from . import mailing, selectors

logger = logging.getLogger(__name__)

# 정기 작업의 주기(10분)와 같다. 다음 실행이 다시 넣으므로 그보다 오래된 작업은 버린다.
QUEUED_TASK_EXPIRES_SECONDS = 600


@shared_task(name="applications.send_contact_notice")
def send_contact_notice(notice_id: int) -> str:
    """안내 한 건을 보내고 결과를 돌려준다. 같은 번호로 여러 번 실행해도 메일은 한 통이다."""
    return mailing.send_contact_notice(notice_id)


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

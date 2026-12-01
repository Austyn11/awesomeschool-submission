"""안내 한 건의 발송(잠금, 발송 직전의 확인, 전송, 결과 기록).

규칙은 docs/spec.md 8절의 "발송"과 "재시도와 실패"다. Celery 작업과 관리 명령이 이 함수
하나를 쓴다. 같은 기록으로 몇 번을 부르든, 동시에 부르든 메일은 한 통이다.
"""

import logging
from datetime import datetime

from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from notifications import mail

from .models import Application, ContactNotice

logger = logging.getLogger(__name__)

# 발송 함수가 돌려주는 결과
SENT = "sent"  # 보냈다
FAILED = "failed"  # 시도를 다 써서 실패로 끝났다
RETRY = "retry"  # 실패했고 시도가 남았다. 대기로 두어 다음 실행이 다시 집는다
CANCELED = "canceled"  # 보낼 필요가 없어져 취소로 바꿨다
SKIPPED = "skipped"  # 아무것도 하지 않았다
# 보냈으나 결과를 적지 못했다. 기록이 대기로 남아 다음 실행이 한 번 더 보낼 수 있다.
UNRECORDED = "unrecorded"
RESULTS = (SENT, RETRY, FAILED, CANCELED, SKIPPED, UNRECORDED)

# 오류 종류를 저장하는 칸(ContactNotice.error_kind)의 길이
ERROR_KIND_MAX_LENGTH = 100


def error_kind_of(exc: BaseException) -> str:
    """저장하고 로그에 쓰는 오류 종류. 예외의 이름뿐이고 문구는 쓰지 않는다."""
    return type(exc).__name__[:ERROR_KIND_MAX_LENGTH]


def send_contact_notice(notice_id: int, *, now: datetime | None = None) -> str:
    """안내 기록 한 건을 보내고 결과(RESULTS 가운데 하나)를 돌려준다.

    예외를 밖으로 내보내지 않는다. 예외의 문구에는 받는 주소가 있을 수 있고, 부르는 쪽
    (작업의 결과, 로그)에 그대로 실린다. 로그에는 번호와 예외의 이름만 쓴다.
    """
    now = now or timezone.now()
    progress = {"delivered": False}
    try:
        result, application_id, error_kind = _send_locked(notice_id, now, progress)
    except Exception as exc:  # noqa: BLE001 - 위의 설명
        # 결과를 적지 못한 오류(DB 등)다. 기록은 대기로 남아 다음 실행이 다시 집는다.
        # 메일이 이미 나갔다면 그 실행이 같은 메일을 한 번 더 보낸다. 그렇게 보고한다.
        result = UNRECORDED if progress["delivered"] else SKIPPED
        logger.error(
            "안내 발송 오류: notice=%s result=%s error=%s", notice_id, result, error_kind_of(exc)
        )
        return result
    logger.info(
        "안내 발송: notice=%s application=%s result=%s error=%s",
        notice_id,
        application_id,
        result,
        error_kind or "-",
    )
    return result


def _send_locked(notice_id: int, now: datetime, progress: dict) -> tuple[str, int | None, str]:
    """(결과, 신청의 번호, 오류 종류). 기록의 잠금을 결과를 적을 때까지 쥔다.

    전송이 끝나면 progress["delivered"]를 켠다. 그 뒤에 결과를 적다가(커밋 포함) 실패하면
    부르는 쪽이 "보냈으나 적지 못했다"를 알 수 있다.
    """
    with transaction.atomic():
        # 잠그는 것은 기록의 행뿐이다(of). 신청 행을 잠그면 신청, 기록의 순서로 잠그는
        # 수동 요청과 순서가 엇갈려 교착이 생길 수 있다. 다른 작업이 잡고 있는 기록은
        # 기다리지 않고 넘긴다(skip_locked).
        notice = (
            ContactNotice.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("application__course")
            .filter(pk=notice_id)
            .first()
        )
        if notice is None:
            # 신청과 함께 지워졌거나 다른 작업이 보내는 중이다.
            return SKIPPED, None, ""
        application = notice.application

        verdict = _check_before_sending(notice, application, now)
        if verdict == CANCELED:
            notice.status = ContactNotice.Status.CANCELED
            notice.save(update_fields=["status"])
        if verdict is not None:
            return verdict, application.pk, ""

        # 메일은 잠금을 쥔 채로 보낸다. 먼저 풀면 같은 기록을 다른 작업이 집는다.
        # 잠금의 길이는 메일 서버 호출의 타임아웃(EMAIL_TIMEOUT)이 묶는다.
        try:
            _deliver(application)
        except Exception as exc:  # noqa: BLE001 - 어떤 실패든 시도 한 번으로 적는다
            notice.record_failure(error_kind_of(exc), now)
            result = FAILED if notice.status == ContactNotice.Status.FAILED else RETRY
            return result, application.pk, notice.error_kind
        progress["delivered"] = True
        notice.record_success(now)
        return SENT, application.pk, ""


def _check_before_sending(
    notice: ContactNotice, application: Application, now: datetime
) -> str | None:
    """발송 직전의 확인(docs/spec.md 8절의 표). 보내도 되면 None이다."""
    today = timezone.localtime(now).date()
    if notice.status != ContactNotice.Status.PENDING:
        return SKIPPED
    if not notice.is_ready_for_attempt(now):
        # 방금 시도한 기록이다. 쌓인 작업이 연달아 집은 것이다.
        return SKIPPED
    if notice.kind == ContactNotice.Kind.MANUAL:
        # 수동 요청은 완료된 신청에도 보내고 날짜를 보지 않는다.
        return None
    if application.status == Application.Status.COMPLETED:
        return CANCELED
    if notice.target_date != application.contact_date or notice.target_date != today:
        return SKIPPED
    return None


def _deliver(application: Application) -> None:
    """그 순간의 신청에서 받는 주소와 내용을 읽어 한 통을 보낸다."""
    context = {"application": application, "course": application.course}
    subject = render_to_string("notifications/contact_notice_subject.txt", context)
    mail.send_mail(
        to=application.email,
        # 제목은 한 줄이다. 값에 줄바꿈이 들어 있어도 헤더가 깨지지 않게 한다.
        subject=" ".join(subject.split()),
        text_body=render_to_string("notifications/contact_notice.txt", context),
        html_body=render_to_string("notifications/contact_notice.html", context),
    )

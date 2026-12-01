"""내보내기의 열 구성과 Sheets 내보내기의 실행(docs/spec.md 10절).

CSV와 Sheets가 같은 열과 같은 행을 쓴다. 출력 형식별 처리만 csv.py와 sheets.py에 있다.
"""

import logging
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from applications.models import Application
from applications.selectors import NOTICE_STATE_LABELS, list_applications, status_label
from common.errors import NON_FIELD, Conflict, ValidationFailed

from . import sheets
from .models import ExportJob

logger = logging.getLogger(__name__)

COLUMNS = (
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

# 스프레드시트 프로그램이 수식의 시작으로 읽는 문자. 탭과 줄바꿈은 흔한 우회다.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def guard_formula(value: str) -> str:
    """수식으로 실행될 수 있는 값을 문자열로 읽히게 한다. 앞에 작은따옴표를 붙인다."""
    if value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def guard_row(row: list[str]) -> list[str]:
    """행의 값마다 guard_formula를 적용한다. 파일을 여는 프로그램이 값을 해석하는 CSV가 쓴다.

    Sheets에는 쓰지 않는다. Sheets에는 값을 문자열 값으로만 써서 수식으로 해석되지 않는다
    (sheets.build_replace_request). 거기에 작은따옴표를 붙이면 시트에 그대로 보인다.
    """
    return [guard_formula(value) for value in row]


def export_rows(applications: Iterable[Application]) -> Iterator[list[str]]:
    """신청마다 COLUMNS 순서의 문자열 행을 낸다. 머리 행은 내지 않는다.

    값은 저장된 그대로다. 수식으로 실행되지 않게 하는 처리는 출력 형식마다 다르다.

    list_applications로 얻은 신청을 받는다(교육과 안내의 상태가 붙어 있다).
    """
    for application in applications:
        created_at = timezone.localtime(application.created_at)
        values = [
            str(application.pk),
            application.course.title,
            application.name,
            application.email,
            application.address,
            application.contact_date.isoformat(),
            status_label(application),
            NOTICE_STATE_LABELS[application.notice_state_value],
            created_at.strftime("%Y-%m-%d %H:%M"),
        ]
        yield values


# 스프레드시트에서 통째로 바꾸는 탭
TAB_TITLE = "신청목록"
# 일시 오류 뒤에 한 번 더 시도하기 전의 대기(초)
RETRY_WAIT_SECONDS = 1
# 다시 시도하려면 남아 있어야 하는 시간(초). 대기와 탭 찾기, 쓰기를 할 만큼이다.
# 이보다 적게 남았으면 끝내지 못할 쓰기를 시작하지 않고 실패로 끝낸다.
RETRY_MIN_SECONDS = 10
# 멈춘 채 남은 기록에 적는 오류 종류
KIND_STALE = "stale"

CODE_NOT_CONFIGURED = "sheets_not_configured"
CODE_IN_PROGRESS = "export_in_progress"
MSG_NOT_CONFIGURED = "Google Sheets 연동이 설정되지 않았습니다. CSV 내려받기를 이용해 주세요."
MSG_IN_PROGRESS = "진행 중인 내보내기가 있습니다. 끝난 뒤 다시 시도해 주세요."
MSG_TOO_MANY_ROWS = (
    "한 번에 {limit:,}행까지 내보낼 수 있습니다. 기간을 줄이거나 CSV로 내려받아 주세요."
)
MSG_RETRY_LATER = "내보내지 못했습니다. 잠시 뒤 다시 시도해 주세요."
# 담당자가 풀 수 있는 실패. 할 일을 알려 준다.
FAILURE_MESSAGES = {
    sheets.KIND_NOT_SHARED: (
        "스프레드시트에 쓸 권한이 없습니다. 스프레드시트를 서비스 계정의 이메일에 "
        "편집자로 공유한 뒤 다시 내보내 주세요."
    ),
    sheets.KIND_NOT_FOUND: (
        "스프레드시트를 찾을 수 없습니다. 설정의 스프레드시트 ID를 확인해 주세요."
    ),
    # 우리가 기다리기를 그만둔 쓰기가 Google에서는 적용됐을 수 있다.
    sheets.KIND_TIMEOUT: (
        "시간 안에 끝내지 못했습니다. 시트가 바뀌었을 수 있으니 시트를 확인한 뒤 "
        "다시 내보내 주세요."
    ),
}


def sheets_configured() -> bool:
    """스프레드시트 ID와 인증 키의 경로가 둘 다 있는가."""
    return bool(settings.GOOGLE_SHEETS_SPREADSHEET_ID and settings.GOOGLE_SERVICE_ACCOUNT_FILE)


def failure_message(error_kind: str) -> str:
    """실패한 기록을 화면에 보여 줄 문구. 오류 종류가 없으면 빈 문자열이다."""
    if not error_kind:
        return ""
    return FAILURE_MESSAGES.get(error_kind, MSG_RETRY_LATER)


def export_to_sheets(
    *,
    actor,
    filters: Mapping[str, Any],
    client=None,
    sleep: Callable[[float], None] = time.sleep,
    now: datetime | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> ExportJob:
    """조건에 맞는 신청으로 스프레드시트의 탭을 통째로 바꾸고 그 기록을 돌려준다.

    요청 안에서 바로 실행한다. 거절(설정 없음, 잘못된 조건, 행 수 초과, 진행 중)은 예외이고
    기록을 남기지 않는다. 쓰기를 시작한 뒤의 실패는 예외가 아니라 상태가 실패인 기록이다.

    이 함수를 트랜잭션 안에서 부르지 않는다. 기록을 실행중으로 커밋한 뒤 Google을 부른다.
    그래야 다른 요청이 진행 중임을 보고, 도중에 서버가 멈춰도 흔적이 남는다.

    Google에 쓰는 시간 전체에 마감이 하나 있다(sheets.TOTAL_SECONDS). 다시 시도도 그 안에서 한다.
    """
    now = now or timezone.now()
    deadline = sheets.Deadline(clock=clock)
    stored = _storable_filters(filters)

    if not sheets_configured():
        raise Conflict(CODE_NOT_CONFIGURED, MSG_NOT_CONFIGURED)
    spreadsheet_id = settings.GOOGLE_SHEETS_SPREADSHEET_ID

    # 접수 순서로 고정한다. 요청이 정렬을 주어도 쓰지 않는다.
    queryset = list_applications({**stored, "ordering": "created_at"})
    limit = settings.SHEETS_EXPORT_MAX_ROWS
    # 한 번만 읽고, 읽은 그 행으로 한도를 본다. 행 수를 따로 세면 그 사이에 접수된 신청으로
    # 한도를 넘겨 쓸 수 있다. 한도보다 한 행 더 읽어 넘었는지를 안다.
    applications = list(queryset[: limit + 1])
    if len(applications) > limit:
        raise ValidationFailed({NON_FIELD: [MSG_TOO_MANY_ROWS.format(limit=limit)]})

    job = _start_job(actor=actor, filters=stored, spreadsheet_id=spreadsheet_id, now=now)

    try:
        rows = [list(COLUMNS), *export_rows(applications)]
        client = client or sheets.get_client()
        url = _replace_tab_with_one_retry(client, spreadsheet_id, rows, deadline, sleep)
    except sheets.SheetsError as exc:
        return _finish(job, status=ExportJob.Status.FAILED, error_kind=exc.kind)
    except Exception as exc:  # noqa: BLE001 - 무슨 일이 있어도 기록을 실행중으로 남기지 않는다
        # 예외의 문구에는 행의 값이 들어 있을 수 있다. 이름만 남긴다.
        return _finish(job, status=ExportJob.Status.FAILED, error_kind=type(exc).__name__)
    return _finish(job, status=ExportJob.Status.SUCCEEDED, row_count=len(rows) - 1, result_url=url)


def _replace_tab_with_one_retry(client, spreadsheet_id: str, rows, deadline, sleep) -> str:
    """탭을 바꾼다. 일시 오류면 시간이 남았을 때만 한 번 더 한다."""
    try:
        return client.replace_tab(spreadsheet_id, TAB_TITLE, rows, deadline=deadline)
    except sheets.TemporarySheetsError as first:
        if deadline.remaining() < RETRY_MIN_SECONDS:
            raise
        sleep(RETRY_WAIT_SECONDS)
        try:
            return client.replace_tab(spreadsheet_id, TAB_TITLE, rows, deadline=deadline)
        except sheets.TemporarySheetsError:
            if first.kind == sheets.KIND_TIMEOUT:
                # 첫 시도에서 끊긴 쓰기가 적용됐을 수 있다. 뒤의 실패가 그 사실을 덮지 않게 한다.
                raise first from None
            raise


def _storable_filters(filters: Mapping[str, Any]) -> dict[str, str]:
    """기록에 남겨도 되는 조건만 남긴다. 검색어는 개인정보라서 받지도 저장하지도 않는다."""
    stored = {}
    for key in ExportJob.FILTER_KEYS:
        value = filters.get(key)
        value = "" if value is None else str(value).strip()
        if value:
            stored[key] = value
    return stored


def _active_job(spreadsheet_id: str) -> ExportJob | None:
    return ExportJob.objects.filter(
        spreadsheet_id=spreadsheet_id, status__in=ExportJob.ACTIVE_STATUSES
    ).first()


def _start_job(*, actor, filters: dict, spreadsheet_id: str, now: datetime) -> ExportJob:
    """기록을 실행중으로 만든다. 진행 중인 기록이 있으면 Conflict다."""
    # 서버가 도중에 멈춰 실행중으로 남은 기록을 먼저 정리한다. 정기 작업에 기대지 않는다.
    cutoff = now - timedelta(minutes=settings.EXPORT_STALE_MINUTES)
    stale = Q(started_at__lt=cutoff) | Q(started_at__isnull=True, created_at__lt=cutoff)
    marked = ExportJob.objects.filter(
        stale, spreadsheet_id=spreadsheet_id, status__in=ExportJob.ACTIVE_STATUSES
    ).update(status=ExportJob.Status.FAILED, error_kind=KIND_STALE, finished_at=now)
    if marked:
        logger.warning("sheets export stale jobs marked failed count=%s", marked)

    active = _active_job(spreadsheet_id)
    if active is None:
        try:
            # 두 요청이 위의 조회를 함께 통과해도 DB 제약이 하나만 받는다.
            # 세이브포인트 안에서 잡아야 바깥 트랜잭션이 있어도 이어서 쓸 수 있다.
            with transaction.atomic():
                return ExportJob.objects.create(
                    requested_by=actor,
                    filters=filters,
                    spreadsheet_id=spreadsheet_id,
                    status=ExportJob.Status.RUNNING,
                    started_at=now,
                )
        except IntegrityError:
            active = _active_job(spreadsheet_id)
    extra = {"job_id": active.pk} if active else {}
    raise Conflict(CODE_IN_PROGRESS, MSG_IN_PROGRESS, extra)


def _finish(job: ExportJob, *, status: str, **fields) -> ExportJob:
    """실행중인 기록을 완료나 실패로 바꾼다.

    그사이 다른 요청이 이 기록을 멈춘 것으로 보고 실패로 바꿨으면 되돌리지 않는다.
    """
    ExportJob.objects.filter(pk=job.pk, status=ExportJob.Status.RUNNING).update(
        status=status, finished_at=timezone.now(), **fields
    )
    job.refresh_from_db()
    # 기록의 번호, 결과, 행 수, 오류 종류만 쓴다. 신청자의 값은 쓰지 않는다.
    logger.info(
        "sheets export job=%s result=%s rows=%s error=%s",
        job.pk,
        job.status,
        job.row_count,
        job.error_kind or "-",
    )
    return job

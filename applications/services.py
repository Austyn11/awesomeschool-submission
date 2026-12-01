"""신청을 쓰는 서비스. 신청의 쓰기는 이 파일만 한다(AGENTS.md "핵심 원칙").

- 화면, API, 정기 작업이 같은 함수를 부른다.
- 입력 형식(길이, 빈 값, 이메일 형식)은 시리얼라이저가 본다. 여기는 업무 규칙만 본다.
- DB에 적기만 한다. 큐에 넣거나 메일을 보내지 않는다. Redis나 메일 서버가 멈춰 있어도
  접수와 예약은 된다.
- 로그에는 번호만 쓴다. 이름, 이메일, 주소를 쓰지 않는다.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from common.errors import NON_FIELD, Conflict, ValidationFailed
from courses.models import Course

from .models import Application, ApplicationStatusLog, ContactNotice
from .selectors import MAIL_FILTERS, notice_state

logger = logging.getLogger(__name__)

# 담당자가 고칠 수 있는 항목. 신청한 교육과 동의 시각은 바꿀 수 없다.
EDITABLE_FIELDS = ("name", "email", "address", "contact_date", "status")

UNIQUE_COURSE_EMAIL_DATE = "applications_application_unique_course_email_date"
CODE_CLOSED = "application_closed"

MSG_COURSE_UNAVAILABLE = "신청할 수 없는 교육입니다."
MSG_COURSE_CLOSED = "모집이 마감된 교육입니다."
MSG_CONSENT_REQUIRED = "개인정보 수집·이용에 동의해 주세요."
MSG_CONTACT_DATE_TOO_EARLY = "연락 가능 날짜는 내일 이후로 선택해 주세요."
MSG_CONTACT_DATE_TOO_LATE = "연락 가능 날짜는 모집 마감 {days}일 전인 {last}까지 선택해 주세요."
MSG_DUPLICATE_EMAIL = "이미 이 교육에 진행 중인 신청이 있습니다."
MSG_SAME_DATE = "같은 이메일과 연락 가능 날짜로 접수된 신청이 이미 있습니다."
MSG_CLOSED = "종료된 신청은 고칠 수 없습니다. 연락 가능 날짜가 지났습니다."
CODE_DATE_PASSED = "contact_date_passed"
MSG_DATE_PASSED = "연락 가능 날짜가 지난 신청은 날짜와 상태를 고칠 수 없습니다."
MSG_NOTICE_PENDING = "보내는 중인 안내가 있습니다."
MSG_NOTICE_ALREADY_SENT = "이미 안내를 보낸 신청입니다. 다시 보내려면 확인해 주세요."
MSG_NOTICE_LIMIT = "오늘은 더 보낼 수 없습니다. 한 신청에 하루 {limit}번까지 보낼 수 있습니다."
MSG_BULK_LIMIT = "한 번에 {limit}건까지 요청할 수 있습니다."


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _contact_date_error(contact_date: date, *, today: date, course: Course) -> str | None:
    """연락 가능 날짜의 범위. 내일부터, 교육의 모집 마감 며칠 전까지다(docs/spec.md 5절)."""
    if contact_date <= today:
        return MSG_CONTACT_DATE_TOO_EARLY
    last = course.last_contact_date()
    if contact_date > last:
        return MSG_CONTACT_DATE_TOO_LATE.format(
            days=settings.CONTACT_DATE_DEADLINE_GAP_DAYS, last=f"{last.month}월 {last.day}일"
        )
    return None


def _is_same_application_error(exc: IntegrityError) -> bool:
    """(교육, 이메일, 연락 가능 날짜) 고유 제약에 걸린 오류인지. 다른 제약의 오류는 그대로 올린다."""
    diag = getattr(exc.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None) == UNIQUE_COURSE_EMAIL_DATE


def _others(course_id: int, email: str, exclude_id: int | None = None):
    """같은 교육에 같은 이메일로 들어온 다른 신청."""
    others = Application.objects.filter(course_id=course_id, email=email)
    return others if exclude_id is None else others.exclude(pk=exclude_id)


def _has_active(course_id: int, email: str, today: date, exclude_id: int | None = None) -> bool:
    """같은 교육에 같은 이메일로 진행 중인(완료도 종료도 아닌) 다른 신청이 있는가.

    Application.is_active_on과 같은 식이다. 같은 순간에 들어온 두 요청은 서로를 보지 못한다.
    내용이 같은 두 요청은 DB의 제약이 하나를 거절하고, 날짜만 다른 두 요청은 둘 다 접수된다
    (docs/spec.md 5절).
    """
    return (
        _others(course_id, email, exclude_id)
        .exclude(status=Application.Status.COMPLETED)
        .filter(contact_date__gte=today)
        .exists()
    )


def create_application(
    *,
    course_slug: str,
    name: str,
    email: str,
    address: str,
    contact_date: date,
    consented: bool,
) -> Application:
    """신청을 접수하고 연락 가능 날짜의 자동 안내를 예약한다(docs/spec.md 5절, 8절).

    신청과 예약은 한 트랜잭션이다. 신청은 됐는데 예약이 빠지는 일이 없다.
    """
    email = _normalize_email(email)
    today = timezone.localdate()

    with transaction.atomic():
        course = Course.objects.published().filter(slug=course_slug).first()
        if course is None:
            raise ValidationFailed({"course": [MSG_COURSE_UNAVAILABLE]})
        if not course.is_open_on(today):
            raise ValidationFailed({NON_FIELD: [MSG_COURSE_CLOSED]})

        errors: dict[str, list[str]] = {}
        if not consented:
            errors["consented"] = [MSG_CONSENT_REQUIRED]
        date_error = _contact_date_error(contact_date, today=today, course=course)
        if date_error:
            errors["contact_date"] = [date_error]
        if _has_active(course.pk, email, today):
            errors["email"] = [MSG_DUPLICATE_EMAIL]
        elif _others(course.pk, email).filter(contact_date=contact_date).exists():
            # 끝난 신청과 날짜까지 같다. DB의 제약에 걸릴 것을 먼저 문구로 답한다.
            errors["email"] = [MSG_SAME_DATE]
        if errors:
            raise ValidationFailed(errors)

        try:
            # 같은 신청이 동시에 두 번 들어오면 위의 검사를 둘 다 통과한다. 고유 제약이 하나만
            # 받는다.
            with transaction.atomic():
                application = Application.objects.create(
                    course=course,
                    name=name,
                    email=email,
                    address=address,
                    contact_date=contact_date,
                    consented_at=timezone.now(),
                )
        except IntegrityError as exc:
            if _is_same_application_error(exc):
                raise ValidationFailed({"email": [MSG_SAME_DATE]}) from None
            raise

        _sync_contact_notice(application)

    logger.info("application created id=%s", application.pk)
    return application


def update_application(
    *,
    application_id: int,
    actor,
    changes: Mapping[str, Any],
    note: str = "",
) -> Application:
    """신청의 내용과 상태를 고친다(docs/spec.md 5절 "수정과 상태 변경").

    바뀐 항목만 검사한다. 지금과 같은 값만 실려 오면 이력을 만들지 않고 거부하지도 않는다.

    종료된 신청(완료되지 않은 채 연락 가능 날짜가 지난 신청)은 고칠 수 없다. 완료된 신청은
    날짜가 지나도 이름, 이메일, 주소를 고칠 수 있지만 날짜와 상태는 고칠 수 없다. 삭제와
    수동 안내는 이 규칙과 무관하다.

    신청 행을 잠근 뒤 실제 이전 상태를 읽는다. 두 담당자가 동시에 바꿔도 이력의 이전 상태가
    어긋나지 않는다. 상태, 이력, 안내 예약은 한 트랜잭션이다.
    """
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown:
        raise ValueError(f"고칠 수 없는 항목입니다: {sorted(unknown)}")

    today = timezone.localdate()

    with transaction.atomic():
        application = Application.objects.select_for_update().get(pk=application_id)

        values = dict(changes)
        if "email" in values:
            values["email"] = _normalize_email(values["email"])
        changed = {
            field: value for field, value in values.items() if getattr(application, field) != value
        }

        if changed and application.is_closed_on(today):
            raise Conflict(CODE_CLOSED, MSG_CLOSED)
        if application.contact_date < today and ({"contact_date", "status"} & set(changed)):
            # 날짜가 지난 완료 신청이다. 내용(이름, 이메일, 주소)은 고칠 수 있지만 날짜와
            # 상태는 고칠 수 없다. 날짜를 옮겨 다시 여는 길을 두지 않는다.
            raise Conflict(CODE_DATE_PASSED, MSG_DATE_PASSED)

        errors: dict[str, list[str]] = {}
        new_date = application.contact_date
        if "contact_date" in changed:
            date_error = _contact_date_error(
                changed["contact_date"],
                today=today,
                course=application.course,
            )
            if date_error:
                errors["contact_date"] = [date_error]
            else:
                new_date = changed["contact_date"]

        # 고친 뒤의 모습. 저장하기 전에 결과를 놓고 규칙을 본다. 받을 수 없는 날짜는 위에서
        # 따로 답하고, 여기서는 지금의 날짜로 본다.
        result = Application(
            status=changed.get("status", application.status), contact_date=new_date
        )
        new_email = changed.get("email", application.email)

        became_active = result.is_active_on(today) and not application.is_active_on(today)
        if result.is_active_on(today) and ("email" in changed or became_active):
            # 진행 중인 신청은 교육과 이메일마다 하나다. 이메일을 바꿨거나 완료를 되돌려
            # 진행 중이 된 경우에 본다.
            if _has_active(application.course_id, new_email, today, application.pk):
                field = "email" if "email" in changed else "status"
                errors[field] = [MSG_DUPLICATE_EMAIL]
        if ("email" in changed or "contact_date" in changed) and not errors:
            same = _others(application.course_id, new_email, application.pk).filter(
                contact_date=new_date
            )
            if same.exists():
                field = "email" if "email" in changed else "contact_date"
                errors[field] = [MSG_SAME_DATE]
        if errors:
            raise ValidationFailed(errors)

        if "status" in changed:
            ApplicationStatusLog.objects.create(
                application=application,
                from_status=application.status,
                to_status=changed["status"],
                changed_by=actor,
                note=note,
            )

        if changed:
            for field, value in changed.items():
                setattr(application, field, value)
            try:
                with transaction.atomic():
                    application.save(update_fields=[*changed, "updated_at"])
            except IntegrityError as exc:
                if _is_same_application_error(exc):
                    field = "email" if "email" in changed else "contact_date"
                    raise ValidationFailed({field: [MSG_SAME_DATE]}) from None
                raise

        _sync_contact_notice(application)

    logger.info(
        "application updated id=%s by=%s fields=%s",
        application.pk,
        actor.pk,
        ",".join(sorted(changed)),
    )
    return application


def delete_application(*, application_id: int, actor) -> None:
    """신청을 실제로 지운다(docs/spec.md 5절 "삭제"). 삭제는 이 함수만 한다.

    상태 이력과 안내 기록(대기 중인 예약 포함)이 함께 지워진다. 되돌릴 수 없다.
    누가 어떤 번호를 지웠는지만 로그에 남긴다.
    """
    with transaction.atomic():
        application = Application.objects.select_for_update().get(pk=application_id)
        application.delete()

    logger.info("application deleted id=%s by=%s", application_id, actor.pk)


def request_manual_notice(
    *, application_id: int, actor, confirm_resend: bool = False
) -> ContactNotice:
    """안내의 수동 발송을 요청한다(docs/spec.md 8절 "수동 발송").

    대기 기록 한 건을 만들고 누른 담당자를 적는다. 여기서 보내지도, 큐에 넣지도 않는다.
    부르는 쪽(뷰)이 저장이 끝난 뒤 큐에 넣고, 넣지 못하면 다음 정기 실행이 보낸다. 완료된
    신청에도 보낼 수 있고, 신청의 상태는 바뀌지 않는다.

    거절하는 순서는 보내는 중인 요청, 확인 없는 재발송, 하루 한도다.
    """
    today = timezone.localdate()
    day_start = timezone.make_aware(datetime.combine(today, time.min))

    with transaction.atomic():
        # 신청 행을 잠가 같은 신청의 요청이 동시에 둘 들어와도 하나만 만든다.
        application = Application.objects.select_for_update().get(pk=application_id)
        notices = ContactNotice.objects.filter(application=application)
        # 이 신청의 안내 기록도 잠근다. 발송 작업은 신청이 아니라 기록의 행을 잡고 보낸다.
        # 보내는 중인 기록이 있으면 끝나기를 기다린 뒤에 본다. 기다리지 않으면 방금 나간
        # 안내를 보지 못하고 확인 없이 한 번 더 보내게 된다.
        list(notices.select_for_update().values_list("pk", flat=True))
        manual = notices.filter(kind=ContactNotice.Kind.MANUAL)

        if manual.filter(status=ContactNotice.Status.PENDING).exists():
            raise Conflict("notice_pending", MSG_NOTICE_PENDING)

        # "이미 보낸 신청"은 지금의 연락 가능 날짜에 보낸 기록이 있는 신청이다.
        already_sent = notices.filter(
            target_date=application.contact_date, status=ContactNotice.Status.SENT
        ).exists()
        if already_sent and not confirm_resend:
            raise Conflict("notice_already_sent", MSG_NOTICE_ALREADY_SENT)

        # 요청한 횟수를 센다. 발송의 결과와 무관하다.
        limit = settings.MANUAL_NOTICE_DAILY_LIMIT
        if manual.filter(created_at__gte=day_start).count() >= limit:
            raise Conflict("notice_limit", MSG_NOTICE_LIMIT.format(limit=limit))

        # 수동으로 손댄 날짜는 담당자의 몫이다. 그 날짜의 자동 예약을 취소해 같은 안내가
        # 두 번 가지 않게 한다. 예약을 맞추는 함수도 이 날짜를 다시 예약하지 않는다.
        notices.filter(
            kind=ContactNotice.Kind.AUTO,
            status=ContactNotice.Status.PENDING,
            target_date=application.contact_date,
        ).update(status=ContactNotice.Status.CANCELED)

        notice = ContactNotice.objects.create(
            application=application,
            target_date=application.contact_date,
            kind=ContactNotice.Kind.MANUAL,
            requested_by=actor,
        )

    logger.info("manual notice requested id=%s by=%s", application_id, actor.pk)
    return notice


@dataclass(frozen=True)
class ManualNoticesResult:
    requested: int
    skipped: int
    # 새로 만든 대기 기록의 번호. 부르는 쪽이 저장이 끝난 뒤 큐에 넣는 데 쓴다.
    # 결과의 비교에는 넣지 않는다. 결과는 건수다.
    notice_ids: tuple[int, ...] = field(default=(), compare=False)


def request_manual_notices(*, application_ids: Sequence[int], actor) -> ManualNoticesResult:
    """여러 건의 수동 발송을 요청한다(docs/spec.md 8절 "여러 건 수동 발송").

    안내가 "미발송"이거나 "실패"인 신청만 받는다. 그 밖의 신청과 없는 번호는 건너뛴다.
    한 건이 거부돼도 나머지는 요청한다.
    """
    ids = list(dict.fromkeys(application_ids))
    limit = settings.MANUAL_NOTICE_BULK_LIMIT
    if len(ids) > limit:
        raise ValidationFailed({"application_ids": [MSG_BULK_LIMIT.format(limit=limit)]})

    notice_ids: list[int] = []
    for application_id in ids:
        try:
            with transaction.atomic():
                application = Application.objects.select_for_update().get(pk=application_id)
                if notice_state(application) not in MAIL_FILTERS:
                    continue
                notice = request_manual_notice(application_id=application_id, actor=actor)
        except (Application.DoesNotExist, Conflict):
            continue
        notice_ids.append(notice.pk)

    result = ManualNoticesResult(
        requested=len(notice_ids),
        skipped=len(ids) - len(notice_ids),
        notice_ids=tuple(notice_ids),
    )
    logger.info(
        "manual notices requested by=%s requested=%s skipped=%s",
        actor.pk,
        result.requested,
        result.skipped,
    )
    return result


def _sync_contact_notice(application: Application) -> None:
    """자동 안내의 예약을 신청의 지금 값에 맞춘다(docs/spec.md 8절).

    무엇이 바뀌었는지 묻지 않고 "예약이 어때야 하는가"를 다시 계산한다. 여러 번 불러도
    결과가 같다. 신청을 쓰는 트랜잭션 안에서 부른다.

    - 완료된 신청은 자동 안내를 보내지 않는다.
    - 자동 안내는 지금의 연락 가능 날짜에만 있어야 한다.
    - 새로 예약하거나 되살리는 것은 날짜가 내일 이후일 때뿐이다. 당일에 완료에서 되돌린
      신청은 시각과 무관하게 담당자가 직접 보낸다.
    - 수동으로 한 번 손댄 날짜는 끝까지 담당자의 몫이다. 그 날짜에 수동 요청의 기록이
      있으면 자동으로 다시 예약하지 않는다.
    - 대기 중인 수동 요청은 지금의 연락 가능 날짜로 따라간다. 곧 나갈 그 한 통이 새 날짜의
      안내다. 따라가지 않으면 수동으로 한 통, 새 날짜에 자동으로 한 통이 나간다.
    - 그 밖에는 수동 요청을 건드리지 않는다. 이미 끝난 기록(발송 완료, 실패)도 건드리지
      않는다.
    """
    notices = ContactNotice.objects.filter(application=application)
    auto = notices.filter(kind=ContactNotice.Kind.AUTO)

    # 아래의 "수동 요청이 있는 날짜" 판단보다 먼저 옮긴다.
    notices.filter(kind=ContactNotice.Kind.MANUAL, status=ContactNotice.Status.PENDING).exclude(
        target_date=application.contact_date
    ).update(target_date=application.contact_date)

    wanted = (
        None if application.status == Application.Status.COMPLETED else application.contact_date
    )

    stale = auto.filter(status=ContactNotice.Status.PENDING)
    if wanted is not None:
        stale = stale.exclude(target_date=wanted)
    stale.update(status=ContactNotice.Status.CANCELED)

    if wanted is None or wanted <= timezone.localdate():
        return
    if notices.filter(kind=ContactNotice.Kind.MANUAL, target_date=wanted).exists():
        return

    existing = auto.filter(target_date=wanted).first()
    if existing is None:
        ContactNotice.objects.create(
            application=application, target_date=wanted, kind=ContactNotice.Kind.AUTO
        )
    elif existing.status == ContactNotice.Status.CANCELED:
        existing.status = ContactNotice.Status.PENDING
        existing.save(update_fields=["status"])

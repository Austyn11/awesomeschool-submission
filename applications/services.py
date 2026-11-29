"""신청을 쓰는 서비스. 신청의 쓰기는 이 파일만 한다(AGENTS.md "핵심 원칙").

- 화면, API, 정기 작업이 같은 함수를 부른다.
- 입력 형식(길이, 빈 값, 이메일 형식)은 시리얼라이저가 본다. 여기는 업무 규칙만 본다.
- DB에 적기만 한다. 큐에 넣거나 메일을 보내지 않는다. Redis나 메일 서버가 멈춰 있어도
  접수와 예약은 된다.
- 로그에는 번호만 쓴다. 이름, 이메일, 주소를 쓰지 않는다.
"""

import logging
from collections.abc import Mapping
from datetime import date
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from common.errors import NON_FIELD, ValidationFailed
from courses.models import Course

from .models import Application, ApplicationStatusLog, ContactNotice

logger = logging.getLogger(__name__)

# 담당자가 고칠 수 있는 항목. 신청한 교육과 동의 시각은 바꿀 수 없다.
EDITABLE_FIELDS = ("name", "email", "address", "contact_date", "status")

UNIQUE_COURSE_EMAIL = "applications_application_unique_course_email"

MSG_COURSE_UNAVAILABLE = "신청할 수 없는 교육입니다."
MSG_COURSE_CLOSED = "모집이 마감된 교육입니다."
MSG_CONSENT_REQUIRED = "개인정보 수집·이용에 동의해 주세요."
MSG_CONTACT_DATE_TOO_EARLY = "연락 가능 날짜는 내일 이후로 선택해 주세요."
MSG_DUPLICATE_EMAIL = "이미 이 교육에 신청한 이메일입니다."


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _is_duplicate_email_error(exc: IntegrityError) -> bool:
    """(교육, 이메일) 고유 제약에 걸린 오류인지. 다른 제약의 오류는 그대로 올린다."""
    diag = getattr(exc.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None) == UNIQUE_COURSE_EMAIL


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
        if contact_date <= today:
            errors["contact_date"] = [MSG_CONTACT_DATE_TOO_EARLY]
        if Application.objects.filter(course=course, email=email).exists():
            errors["email"] = [MSG_DUPLICATE_EMAIL]
        if errors:
            raise ValidationFailed(errors)

        try:
            # 같은 신청이 동시에 들어오면 위의 검사를 둘 다 통과한다. 고유 제약이 하나만 받는다.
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
            if _is_duplicate_email_error(exc):
                raise ValidationFailed({"email": [MSG_DUPLICATE_EMAIL]}) from None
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

    바뀐 항목만 검사한다. 그래서 연락 가능 날짜가 이미 지난 신청도 주소나 상태를 고칠 수
    있다. 지금과 같은 상태가 실려 오면 이력을 만들지 않고 거부하지도 않는다.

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

        errors: dict[str, list[str]] = {}
        if "email" in changed:
            duplicates = Application.objects.filter(
                course_id=application.course_id, email=changed["email"]
            ).exclude(pk=application.pk)
            if duplicates.exists():
                errors["email"] = [MSG_DUPLICATE_EMAIL]
        if "contact_date" in changed and changed["contact_date"] <= today:
            errors["contact_date"] = [MSG_CONTACT_DATE_TOO_EARLY]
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
                if _is_duplicate_email_error(exc):
                    raise ValidationFailed({"email": [MSG_DUPLICATE_EMAIL]}) from None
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
    - 수동 요청과 이미 끝난 기록(발송 완료, 실패)은 건드리지 않는다.
    """
    notices = ContactNotice.objects.filter(application=application)
    auto = notices.filter(kind=ContactNotice.Kind.AUTO)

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

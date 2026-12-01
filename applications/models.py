"""신청, 상태 이력, 안내 기록.

신청은 applications/services.py와 selectors.py를 거쳐서만 읽고 쓴다(AGENTS.md "핵심 원칙").
"""

from datetime import datetime, timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone


class Application(models.Model):
    """신청. 개인정보라서 삭제 표시가 없다. 삭제하면 행을 지운다(docs/spec.md 5절)."""

    class Status(models.TextChoices):
        RECEIVED = "received", "접수"
        REVIEWING = "reviewing", "확인중"
        COMPLETED = "completed", "완료"

    course = models.ForeignKey(
        "courses.Course", on_delete=models.PROTECT, related_name="applications"
    )
    name = models.CharField("이름", max_length=100)
    email = models.EmailField("이메일")
    address = models.CharField("주소", max_length=255)
    contact_date = models.DateField("연락 가능 날짜")
    status = models.CharField("상태", max_length=20, choices=Status, default=Status.RECEIVED)
    consented_at = models.DateTimeField("개인정보 동의 시각")
    created_at = models.DateTimeField("접수 시각", auto_now_add=True)
    updated_at = models.DateTimeField("수정 시각", auto_now=True)

    class Meta:
        constraints = [
            # 진행 중인 신청이 하나인지는 서비스가 본다. "진행 중"은 오늘의 날짜에 따라 달라져
            # 제약으로 적을 수 없다. 이 제약은 같은 신청이 동시에 두 번 들어오는 것을 막는다.
            # 내용이 같으면 날짜도 같다. 완료된 신청 뒤의 재신청은 날짜가 다르면 걸리지 않는다.
            models.UniqueConstraint(
                fields=["course", "email", "contact_date"],
                name="applications_application_unique_course_email_date",
            ),
            models.CheckConstraint(
                condition=Q(email=Lower("email")), name="applications_application_email_lowercase"
            ),
        ]
        indexes = [
            models.Index(fields=["contact_date"], name="application_contact_date_idx"),
            models.Index(fields=["created_at"], name="application_created_at_idx"),
        ]

    def __str__(self) -> str:
        # 이름이나 이메일을 넣지 않는다. 로그와 오류 기록에 그대로 찍힐 수 있다.
        return f"신청 {self.pk}"

    def is_deadline_passed_on(self, today) -> bool:
        """교육의 모집 마감일이 지났는가. 마감일 당일은 지난 것이 아니다.

        이때부터 신청의 날짜와 상태를 고칠 수 없다. 담당자는 모집이 마감되기 전까지 신청을
        처리한다(docs/spec.md 5절 "미처리").
        """
        return self.course.application_deadline < today

    def is_closed_on(self, today) -> bool:
        """미처리 신청인가. 완료되지 않은 채 교육의 모집 마감일이 지났다(docs/spec.md 5절 "미처리").

        저장하지 않는 값이다. 연락 가능 날짜가 지났어도 모집 마감일까지는 미처리가 아니다.
        완료된 신청은 미처리가 되지 않는다. 목록의 조건과 표시는 같은 식을 쿼리로 쓴다
        (selectors.with_closed_state).
        """
        return self.status != self.Status.COMPLETED and self.is_deadline_passed_on(today)

    def is_active_on(self, today) -> bool:
        """진행 중인 신청인가. 완료도 미처리도 아니다."""
        return self.status != self.Status.COMPLETED and not self.is_deadline_passed_on(today)


class ApplicationStatusLog(models.Model):
    """상태 변경의 이력. 고치거나 지우는 경로가 없고, 신청과 함께 지워질 뿐이다."""

    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="status_logs"
    )
    from_status = models.CharField("이전 상태", max_length=20, choices=Application.Status)
    to_status = models.CharField("새 상태", max_length=20, choices=Application.Status)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    note = models.CharField("메모", max_length=500, blank=True)
    created_at = models.DateTimeField("바꾼 시각", auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"신청 {self.application_id}의 상태 이력 {self.pk}"


# 받는 주소가 거부된 실패. 담당자가 주소를 고쳐 다시 보낼 수 있다.
ADDRESS_ERROR_KINDS = frozenset({"SMTPRecipientsRefused"})
FAILURE_TONE_LABELS = {"address": "주소 확인", "error": "발송 오류"}


def failure_tone_of(error_kind: str) -> str:
    """실패의 종류. 받는 주소의 문제("address")와 그 밖("error")을 나눈다."""
    return "address" if error_kind in ADDRESS_ERROR_KINDS else "error"


class ContactNotice(models.Model):
    """연락 안내 한 건. 예약이면서 발송 결과의 기록이다(docs/spec.md 8절).

    받는 주소와 본문을 저장하지 않는다. 보내는 순간의 신청에서 읽는다.
    """

    class Kind(models.TextChoices):
        AUTO = "auto", "자동"
        MANUAL = "manual", "수동"

    class Status(models.TextChoices):
        PENDING = "pending", "대기"
        SENT = "sent", "발송 완료"
        FAILED = "failed", "실패"
        CANCELED = "canceled", "취소"

    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="contact_notices"
    )
    # 이 안내가 대상으로 하는 연락 가능 날짜. 실행한 날짜가 아니다.
    # 수동은 요청한 때의 연락 가능 날짜다. 대기 중에 신청의 날짜가 바뀌면 따라 옮긴다.
    target_date = models.DateField("기준 날짜")
    kind = models.CharField("구분", max_length=10, choices=Kind)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    status = models.CharField("상태", max_length=10, choices=Status, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField("시도 횟수", default=0)
    created_at = models.DateTimeField("만든 시각", auto_now_add=True)
    last_attempted_at = models.DateTimeField("마지막 시도 시각", null=True, blank=True)
    sent_at = models.DateTimeField("발송 시각", null=True, blank=True)
    # 예외의 이름만 저장한다. 메일 서버의 오류 문구에는 받는 사람의 주소가 들어 있을 수 있다.
    error_kind = models.CharField("오류 종류", max_length=100, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            # 자동 안내는 (신청, 기준 날짜)마다 하나다. 취소된 것도 센다. 되살릴 때 그 행을 쓴다.
            models.UniqueConstraint(
                fields=["application", "target_date"],
                condition=Q(kind="auto"),
                name="applications_contactnotice_unique_auto_per_date",
            ),
            # 보내는 중인 수동 요청은 신청마다 하나다.
            models.UniqueConstraint(
                fields=["application"],
                condition=Q(kind="manual", status="pending"),
                name="applications_contactnotice_one_pending_manual",
            ),
            models.CheckConstraint(
                condition=(
                    Q(kind="manual", requested_by__isnull=False)
                    | Q(kind="auto", requested_by__isnull=True)
                ),
                name="applications_contactnotice_requester_matches_kind",
            ),
        ]
        indexes = [
            models.Index(
                fields=["target_date"],
                condition=Q(status="pending"),
                name="notice_pending_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"신청 {self.application_id}의 안내 {self.pk}"

    def max_attempts(self) -> int:
        """자동은 설정값만큼, 수동은 한 번만 시도한다. 수동은 담당자가 결과를 보고 다시 누른다."""
        if self.kind == self.Kind.MANUAL:
            return 1
        return settings.CONTACT_NOTICE_MAX_ATTEMPTS

    @staticmethod
    def retry_interval() -> timedelta:
        """실패한 시도 뒤에 다시 시도하기까지 두는 최소 간격."""
        return timedelta(minutes=settings.CONTACT_NOTICE_RETRY_MINUTES)

    def is_ready_for_attempt(self, now: datetime | None = None) -> bool:
        """시도한 적이 없거나 마지막 시도에서 간격이 지났다.

        같은 기록의 발송 작업이 몇 개가 연달아 와도 시도는 간격마다 한 번이다. 워커가 멈춘
        동안 쌓인 작업이 한꺼번에 돌 때 메일 서버의 잠깐의 오류로 시도가 다 소진되지 않는다.
        """
        if self.last_attempted_at is None:
            return True
        return (now or timezone.now()) - self.last_attempted_at >= self.retry_interval()

    def record_success(self, now: datetime | None = None) -> None:
        now = now or timezone.now()
        self.attempts += 1
        self.status = self.Status.SENT
        self.sent_at = now
        self.last_attempted_at = now
        self.error_kind = ""
        self.save(
            update_fields=["attempts", "status", "sent_at", "last_attempted_at", "error_kind"]
        )

    def record_failure(self, error_kind: str, now: datetime | None = None) -> None:
        """실패 한 번을 적는다. 시도가 남았으면 대기로 두어 다음 실행이 다시 집게 한다."""
        self.attempts += 1
        self.last_attempted_at = now or timezone.now()
        self.error_kind = error_kind
        if self.attempts >= self.max_attempts():
            self.status = self.Status.FAILED
        self.save(update_fields=["attempts", "status", "last_attempted_at", "error_kind"])

    def failure_tone(self) -> str | None:
        if self.status != self.Status.FAILED:
            return None
        return failure_tone_of(self.error_kind)

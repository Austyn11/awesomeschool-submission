from django.conf import settings
from django.db import models
from django.db.models import Q


class ExportJob(models.Model):
    """Google Sheets 내보내기 작업 한 건(docs/spec.md 10절). 작업의 상태는 이 기록이 기준이다."""

    class Status(models.TextChoices):
        QUEUED = "queued", "대기"
        RUNNING = "running", "실행중"
        SUCCEEDED = "succeeded", "완료"
        FAILED = "failed", "실패"

    # 저장하는 필터 조건. 이름이나 이메일 검색어는 개인정보라서 저장하지 않는다.
    FILTER_KEYS = ("course", "status", "contact_date_from", "contact_date_to")
    ACTIVE_STATUSES = (Status.QUEUED, Status.RUNNING)

    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    filters = models.JSONField("필터 조건", default=dict, blank=True)
    spreadsheet_id = models.CharField("스프레드시트 ID", max_length=100)
    status = models.CharField("상태", max_length=10, choices=Status, default=Status.QUEUED)
    row_count = models.PositiveIntegerField("내보낸 행 수", null=True, blank=True)
    result_url = models.URLField("결과 주소", blank=True)
    # 오류의 종류만 저장한다. 오류 문구를 저장하지 않는다.
    error_kind = models.CharField("오류 종류", max_length=100, blank=True)
    created_at = models.DateTimeField("만든 시각", auto_now_add=True)
    started_at = models.DateTimeField("시작 시각", null=True, blank=True)
    finished_at = models.DateTimeField("완료 시각", null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            # 진행 중인 내보내기는 스프레드시트마다 하나다. 버튼을 끄는 것만으로 막지 않는다.
            models.UniqueConstraint(
                fields=["spreadsheet_id"],
                condition=Q(status__in=["queued", "running"]),
                name="exports_exportjob_one_active_per_sheet",
            ),
        ]

    def __str__(self) -> str:
        return f"내보내기 작업 {self.pk}"

    def save(self, *args, **kwargs):
        unknown = set(self.filters) - set(self.FILTER_KEYS)
        if unknown:
            raise ValueError(f"저장할 수 없는 필터 조건입니다: {sorted(unknown)}")
        super().save(*args, **kwargs)

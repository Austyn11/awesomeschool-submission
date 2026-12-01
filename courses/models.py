from datetime import date, timedelta

from django.conf import settings
from django.db import models

# 교육 목록 한 페이지의 수. 포털의 화면과 공개 API가 같은 수로 나눈다.
COURSES_PER_PAGE = 6


def _first_open_deadline(day: date) -> date:
    """그 날짜에 모집 중이려면 모집 마감일이 이 날짜 이후여야 한다. Course.is_open_on과 같은 식이다."""
    return day + timedelta(days=settings.CONTACT_DATE_DEADLINE_GAP_DAYS + 1)


class CourseQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_published=True)

    def open_on(self, day: date):
        """그 날짜에 모집 중인 교육. Course.is_open_on과 같은 식을 쿼리로 쓴다."""
        return self.filter(application_deadline__gte=_first_open_deadline(day))

    def in_list_order(self, day: date):
        """목록의 순서. 그 날짜에 모집 중인 교육이 먼저이고, 마감이 가까운 것부터다.

        마감된 교육은 그 뒤에 마감일 순서로 둔다. 마감일이 같으면 등록한 순서다.
        """
        is_closed = models.Case(
            models.When(application_deadline__gte=_first_open_deadline(day), then=0),
            default=1,
            output_field=models.IntegerField(),
        )
        return self.annotate(list_is_closed=is_closed).order_by(
            "list_is_closed", "application_deadline", "id"
        )


class Course(models.Model):
    """교육. 등록하는 화면이 없고 샘플 데이터 명령으로 넣는다(docs/spec.md 4절)."""

    title = models.CharField("제목", max_length=200)
    slug = models.SlugField("슬러그", unique=True)
    summary = models.CharField("한 줄 소개", max_length=200)
    description = models.TextField("설명")
    image = models.ImageField("대표 이미지", upload_to="courses/", blank=True)
    is_published = models.BooleanField("공개 여부", default=False)
    application_deadline = models.DateField("모집 마감일")
    created_at = models.DateTimeField("만든 시각", auto_now_add=True)

    objects = CourseQuerySet.as_manager()

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.title

    def last_contact_date(self) -> date:
        """고를 수 있는 가장 늦은 연락 가능 날짜. 모집 마감일의 정해진 날수 전이다."""
        return self.application_deadline - timedelta(days=settings.CONTACT_DATE_DEADLINE_GAP_DAYS)

    def last_application_day(self) -> date:
        """신청을 받는 마지막 날. 연락 가능 날짜는 내일부터라 마지막 날짜의 하루 전이다."""
        return self.last_contact_date() - timedelta(days=1)

    def is_open_on(self, day: date) -> bool:
        """그 날짜에 모집 중인지. 고를 수 있는 연락 가능 날짜가 남아 있는 날까지다.

        모집 마감일보다 먼저 닫힌다. 연락 가능 날짜가 마감일의 정해진 날수 전까지여야 해서,
        그 뒤에는 신청해도 고를 날짜가 없다(docs/spec.md 4절).

        공개 여부는 보지 않는다. 공개되지 않은 교육은 주소 자체가 없는 것이고(404),
        마감된 교육은 소개 페이지가 열린 채 신청만 받지 않는다.
        """
        return day <= self.last_application_day()


class CurriculumItem(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="curriculum_items")
    order = models.PositiveSmallIntegerField("순서")
    title = models.CharField("제목", max_length=200)
    description = models.TextField("설명", blank=True)

    class Meta:
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "order"], name="courses_curriculumitem_unique_order"
            ),
        ]

    def __str__(self) -> str:
        return self.title

from datetime import date

from django.db import models

# 교육 목록 한 페이지의 수. 포털의 화면과 공개 API가 같은 수로 나눈다.
COURSES_PER_PAGE = 6


class CourseQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_published=True)

    def open_on(self, day: date):
        """그 날짜에 모집 중인 교육. Course.is_open_on과 같은 식을 쿼리로 쓴다."""
        return self.filter(
            models.Q(application_deadline__isnull=True) | models.Q(application_deadline__gte=day)
        )


class Course(models.Model):
    """교육. 등록하는 화면이 없고 샘플 데이터 명령으로 넣는다(docs/spec.md 4절)."""

    title = models.CharField("제목", max_length=200)
    slug = models.SlugField("슬러그", unique=True)
    summary = models.CharField("한 줄 소개", max_length=200)
    description = models.TextField("설명")
    image = models.ImageField("대표 이미지", upload_to="courses/", blank=True)
    is_published = models.BooleanField("공개 여부", default=False)
    application_deadline = models.DateField("모집 마감일", null=True, blank=True)
    created_at = models.DateTimeField("만든 시각", auto_now_add=True)

    objects = CourseQuerySet.as_manager()

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.title

    def is_open_on(self, day: date) -> bool:
        """그 날짜에 모집 중인지. 마감일 당일까지 접수하고 다음 날부터 마감이다.

        공개 여부는 보지 않는다. 공개되지 않은 교육은 주소 자체가 없는 것이고(404),
        마감된 교육은 소개 페이지가 열린 채 신청만 받지 않는다.
        """
        return self.application_deadline is None or day <= self.application_deadline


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

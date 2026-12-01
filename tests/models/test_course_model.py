from datetime import date

import pytest
from django.db import IntegrityError, transaction

from courses.models import Course, CurriculumItem
from tests.factories import make_course

pytestmark = pytest.mark.django_db


def test_app03_course_is_open_through_deadline_day_and_closed_after():
    course = make_course(application_deadline=date(2026, 3, 10))
    assert course.is_open_on(date(2026, 3, 9)) is True
    assert course.is_open_on(date(2026, 3, 10)) is True
    assert course.is_open_on(date(2026, 3, 11)) is False


def test_app03_course_without_deadline_is_always_open():
    course = make_course(application_deadline=None)
    assert course.is_open_on(date(2026, 3, 10)) is True
    assert course.is_open_on(date(2099, 1, 1)) is True


def test_is_open_on_ignores_publication():
    course = make_course(is_published=False)
    assert course.is_open_on(date(2026, 3, 10)) is True


def test_published_returns_only_published_courses():
    shown = make_course(is_published=True)
    make_course(is_published=False)
    assert list(Course.objects.published()) == [shown]


def test_slug_is_unique():
    make_course(slug="ai-basics")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_course(slug="ai-basics")


def test_curriculum_order_is_unique_per_course():
    course, other = make_course(), make_course()
    CurriculumItem.objects.create(course=course, order=1, title="1주차")
    CurriculumItem.objects.create(course=other, order=1, title="1주차")
    with pytest.raises(IntegrityError), transaction.atomic():
        CurriculumItem.objects.create(course=course, order=1, title="또 1주차")


def test_curriculum_items_are_ordered_and_deleted_with_course():
    course = make_course()
    CurriculumItem.objects.create(course=course, order=2, title="둘째")
    CurriculumItem.objects.create(course=course, order=1, title="첫째")
    assert [item.title for item in course.curriculum_items.all()] == ["첫째", "둘째"]

    course.delete()
    assert CurriculumItem.objects.count() == 0


def test_course02_open_on_returns_courses_open_on_that_day():
    # 마감일 당일까지 모집 중이다. 마감일이 없으면 언제나 모집 중이다.
    make_course(slug="no-deadline")
    make_course(slug="last-day", application_deadline=date(2026, 3, 10))
    make_course(slug="closed", application_deadline=date(2026, 3, 9))

    found = Course.objects.open_on(date(2026, 3, 10))

    assert [course.slug for course in found] == ["no-deadline", "last-day"]
    # 한 행에 답하는 is_open_on과 같은 답이다.
    for course in Course.objects.all():
        assert course.is_open_on(date(2026, 3, 10)) == (course in found)

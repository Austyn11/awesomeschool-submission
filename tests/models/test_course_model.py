from datetime import date

import pytest
from django.db import IntegrityError, transaction

from courses.models import Course, CurriculumItem
from tests.factories import make_course

pytestmark = pytest.mark.django_db


def test_app09_last_contact_date_is_a_week_before_deadline():
    course = make_course(application_deadline=date(2026, 3, 18))
    assert course.last_contact_date() == date(2026, 3, 11)


def test_app03_course_is_open_while_a_contact_date_can_still_be_chosen():
    # 연락 가능 날짜는 내일부터 마감 7일 전까지다. 고를 날짜가 남은 날까지 신청을 받는다.
    course = make_course(application_deadline=date(2026, 3, 18))
    assert course.last_application_day() == date(2026, 3, 10)
    assert course.is_open_on(date(2026, 3, 9)) is True
    assert course.is_open_on(date(2026, 3, 10)) is True
    # 3월 11일에 고를 수 있는 가장 이른 날짜는 12일인데 마지막 날짜가 11일이다.
    assert course.is_open_on(date(2026, 3, 11)) is False
    assert course.is_open_on(date(2026, 3, 18)) is False


def test_app03_deadline_is_required():
    with pytest.raises(IntegrityError), transaction.atomic():
        make_course(application_deadline=None)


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
    make_course(slug="far", application_deadline=date(2026, 6, 30))
    make_course(slug="last-day", application_deadline=date(2026, 3, 18))
    make_course(slug="last-week", application_deadline=date(2026, 3, 17))
    make_course(slug="closed", application_deadline=date(2026, 3, 9))

    found = Course.objects.open_on(date(2026, 3, 10))

    assert [course.slug for course in found] == ["far", "last-day"]
    # 한 행에 답하는 is_open_on과 같은 답이다.
    for course in Course.objects.all():
        assert course.is_open_on(date(2026, 3, 10)) == (course in found)


def test_course02_list_order_puts_open_courses_first_by_nearest_deadline():
    # 오늘은 2026-03-10이다. 모집 중인 교육을 마감이 가까운 순서로, 그 뒤에 마감된 교육을 둔다.
    make_course(slug="closed-old", application_deadline=date(2026, 2, 1))
    make_course(slug="open-far", application_deadline=date(2026, 7, 1))
    make_course(slug="closed-last-week", application_deadline=date(2026, 3, 17))
    make_course(slug="open-near", application_deadline=date(2026, 3, 18))
    make_course(slug="open-same-day-a", application_deadline=date(2026, 5, 1))
    make_course(slug="open-same-day-b", application_deadline=date(2026, 5, 1))

    ordered = Course.objects.in_list_order(date(2026, 3, 10))

    assert [course.slug for course in ordered] == [
        "open-near",
        "open-same-day-a",
        "open-same-day-b",
        "open-far",
        "closed-old",
        "closed-last-week",
    ]

"""포털의 화면. docs/spec.md 4절, 6절."""

from datetime import date

import pytest

from tests.factories import make_course

pytestmark = pytest.mark.django_db


def html(response):
    return response.content.decode()


# 교육 목록


def test_course01_list_page_shows_only_published(client):
    make_course(slug="open", title="공개된 교육")
    make_course(slug="hidden", title="숨긴 교육", is_published=False)

    response = client.get("/")

    assert response.status_code == 200
    page = html(response)
    assert "공개된 교육" in page
    assert 'href="/courses/open/"' in page
    assert "숨긴 교육" not in page
    assert "/courses/hidden/" not in page


def test_course_list_page_marks_closed_course(client):
    # 오늘은 2026-03-10이다.
    make_course(slug="closed", application_deadline=date(2026, 3, 9))
    make_course(slug="last-day", application_deadline=date(2026, 3, 10))

    response = client.get("/")

    states = {course.slug: is_open for course, is_open in response.context["courses"]}
    assert states == {"closed": False, "last-day": True}
    page = html(response)
    # 색만으로 구분하지 않고 글자로 적는다.
    assert page.count("모집 마감") == 1
    assert "3월 10일까지 모집" in page


def test_course_list_page_shows_image_or_placeholder(client):
    make_course(slug="with-image", image="courses/with-image.png")
    make_course(slug="without-image")

    page = html(client.get("/"))

    assert page.count("<img") == 1
    assert 'src="/media/courses/with-image.png"' in page
    assert page.count("course-card__placeholder") == 1


def test_course_list_page_without_courses_shows_notice(client):
    make_course(slug="hidden", is_published=False)

    response = client.get("/")

    assert response.status_code == 200
    assert "지금은 신청할 수 있는 교육이 없습니다" in html(response)

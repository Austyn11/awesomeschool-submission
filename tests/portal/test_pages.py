"""포털의 화면. docs/spec.md 4절, 6절."""

import re
from datetime import date

import pytest

from courses.models import CurriculumItem
from tests.factories import kst, make_course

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


# 교육 소개와 신청 폼


def test_course01_detail_page_of_unpublished_is_404(client):
    make_course(slug="hidden", is_published=False)

    assert client.get("/courses/hidden/").status_code == 404
    assert client.get("/courses/no-such-course/").status_code == 404


def test_course_detail_page_shows_title_summary_image_curriculum(client):
    course = make_course(
        slug="open",
        title="공개된 교육",
        summary="한 줄로 적은 소개",
        description="첫 문단\n\n둘째 문단",
        image="courses/open.png",
    )
    CurriculumItem.objects.create(course=course, order=2, title="둘째 주제", description="나중")
    CurriculumItem.objects.create(course=course, order=1, title="첫째 주제", description="먼저")

    response = client.get("/courses/open/")

    assert response.status_code == 200
    page = html(response)
    assert "공개된 교육" in page
    assert "한 줄로 적은 소개" in page
    assert "<p>첫 문단</p>" in page
    assert 'src="/media/courses/open.png"' in page
    assert "<ol" in page
    assert page.index("첫째 주제") < page.index("둘째 주제")


def test_course_detail_page_has_form_fields_and_consent_text(client):
    make_course(slug="open")

    response = client.get("/courses/open/")

    page = html(response)
    assert response.context["is_open"] is True
    assert 'data-course="open"' in page
    for name in ["name", "email", "address", "contact_date", "consented"]:
        assert f'name="{name}"' in page
        # 입력란마다 라벨과 오류 자리가 있고 서로 이어져 있다.
        assert f'for="field-{name}"' in page
        assert f'id="error-{name}"' in page
        assert f'aria-describedby="error-{name}' in page
    # 연락 가능 날짜는 내일부터 고를 수 있다. 오늘은 2026-03-10이다.
    assert 'min="2026-03-11"' in page
    # 가장 늦은 날짜는 접수일부터 90일이다.
    assert 'max="2026-06-08"' in page
    # 동의 문구에 수집하는 항목과 이용 목적을 적는다. 보유 기간은 약속하지 않는다.
    assert "이름, 이메일, 주소, 연락 가능 날짜" in page
    assert "신청의 접수와 교육 안내" in page
    assert "보유" not in page


def test_course_detail_page_form_posts_when_script_is_missing(client):
    make_course(slug="open")

    page = html(client.get("/courses/open/"))

    # 스크립트가 붙지 않으면 브라우저가 폼을 직접 제출한다. method가 없으면 GET이라
    # 이름, 이메일, 주소가 주소창과 접근 로그에 실린다.
    form = re.search(r"<form\b[^>]*data-application-form[^>]*>", page)
    assert form is not None
    assert re.search(r'\bmethod="post"', form.group(0))


def test_app02_detail_page_earliest_contact_date_is_korean_tomorrow(client, frozen_today):
    make_course(slug="open")
    # 한국 시간 3월 10일 00:30은 UTC로 3월 9일 15:30이다. 내일은 11일이다.
    frozen_today.move_to(kst(2026, 3, 10, 0, 30))

    page = html(client.get("/courses/open/"))

    assert 'min="2026-03-11"' in page


def test_course_detail_page_of_closed_course_shows_notice_instead_of_form(client):
    make_course(slug="closed", application_deadline=date(2026, 3, 9))

    response = client.get("/courses/closed/")

    assert response.status_code == 200
    page = html(response)
    assert response.context["is_open"] is False
    assert "모집이 마감" in page
    # 폼의 마크업을 내려보내지 않는다.
    assert "<form" not in page
    assert 'name="email"' not in page
    assert "application-form.js" not in page


def test_course_detail_page_sets_csrf_cookie(client):
    make_course(slug="open")

    response = client.get("/courses/open/")

    # 비회원이 폼을 보낼 수 있어야 한다.
    assert "csrftoken" in response.cookies
    assert 'name="csrf-token"' in html(response)

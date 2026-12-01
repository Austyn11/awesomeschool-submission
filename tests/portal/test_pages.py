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
    make_course(slug="closed", application_deadline=date(2026, 3, 17))
    make_course(slug="last-day", application_deadline=date(2026, 3, 18))

    response = client.get("/")

    states = {course.slug: is_open for course, is_open in response.context["courses"]}
    assert states == {"closed": False, "last-day": True}
    page = html(response)
    # 색만으로 구분하지 않고 글자로 적는다. 상태는 둘뿐이다: 모집 중, 모집 마감.
    assert page.count('course-card__status--closed">모집 마감') == 1
    assert page.count('course-card__status">모집 중') == 1
    # 마감일이 있든 없든 모집 중인 교육의 표시는 같다.
    assert "까지 모집" not in page


def test_course_list_page_marks_open_courses_the_same_near_or_far_from_deadline(client):
    make_course(slug="near", application_deadline=date(2026, 3, 20))
    make_course(slug="far", application_deadline=date(2026, 7, 1))

    page = html(client.get("/"))

    assert page.count('course-card__status">모집 중') == 2


def test_course02_list_page_shows_all_courses_by_default(client):
    # 오늘은 2026-03-10이다.
    make_course(slug="open", title="모집 중인 교육")
    make_course(slug="closed", title="마감된 교육", application_deadline=date(2026, 3, 17))

    response = client.get("/")

    page = html(response)
    assert "모집 중인 교육" in page
    assert "마감된 교육" in page
    # 고르는 칸이 있고 "전체 보기"가 골라져 있다.
    assert re.search(r'<select[^>]*name="show"', page)
    assert re.search(r'<option value=""\s+selected>전체 보기</option>', page)
    assert re.search(r'<option value="open"\s*>모집 중인 교육만</option>', page)


def test_course02_list_page_can_show_only_open_courses(client):
    make_course(slug="open", title="모집 중인 교육")
    make_course(slug="last-day", title="오늘까지인 교육", application_deadline=date(2026, 3, 18))
    make_course(slug="closed", title="마감된 교육", application_deadline=date(2026, 3, 17))
    make_course(slug="hidden", title="숨긴 교육", is_published=False)

    response = client.get("/", {"show": "open"})

    page = html(response)
    assert [course.slug for course, _ in response.context["courses"]] == ["last-day", "open"]
    assert "마감된 교육" not in page
    assert "숨긴 교육" not in page
    assert re.search(r'<option value="open"\s+selected>모집 중인 교육만</option>', page)


def test_course02_unknown_show_value_shows_all(client):
    make_course(slug="closed", title="마감된 교육", application_deadline=date(2026, 3, 17))

    page = html(client.get("/", {"show": "nonsense"}))

    assert "마감된 교육" in page
    assert re.search(r'<option value=""\s+selected>전체 보기</option>', page)


def test_course02_open_filter_without_open_courses_shows_its_own_notice(client):
    make_course(slug="closed", title="마감된 교육", application_deadline=date(2026, 3, 17))

    page = html(client.get("/", {"show": "open"}))

    assert "지금 모집 중인 교육이 없습니다" in page
    # 고르는 칸은 남아 있어 전체 보기로 돌아갈 수 있다.
    assert re.search(r'<select[^>]*name="show"', page)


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
    make_course(slug="open", application_deadline=date(2026, 6, 15))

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
    # 가장 늦은 날짜는 모집 마감(6월 15일)의 7일 전이다.
    assert 'max="2026-06-08"' in page
    # 모집 마감일과 날짜를 고를 수 있는 범위를 한 문장씩 알린다.
    assert (
        "모집 마감일은 6월 15일입니다. 연락 가능 날짜는 마감 7일 전까지 지정할 수 있습니다." in page
    )
    assert "신청은 그보다 먼저 닫힙니다" not in page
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
    make_course(slug="closed", application_deadline=date(2026, 3, 17))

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


def test_course03_list_page_shows_six_courses_and_links_to_next_page(client):
    for number in range(1, 8):
        make_course(slug=f"course-{number}", title=f"교육 {number}번")

    first = client.get("/")
    second = client.get("/", {"page": 2})

    assert [course.slug for course, _ in first.context["courses"]] == [
        f"course-{n}" for n in range(1, 7)
    ]
    assert [course.slug for course, _ in second.context["courses"]] == ["course-7"]
    page = html(first)
    assert re.search(r'<a[^>]*href="/\?page=2"[^>]*rel="next"', page)
    assert "1 / 2" in page
    assert 'rel="prev"' not in page
    assert re.search(r'<a[^>]*href="/"[^>]*rel="prev"', html(second))


def test_course03_list_page_pager_keeps_the_chosen_view(client):
    for number in range(1, 8):
        make_course(slug=f"course-{number}")

    page = html(client.get("/", {"show": "open"}))

    assert re.search(r'href="/\?show=open&amp;page=2"', page)


@pytest.mark.parametrize("page", ["99", "3", "0", "-1", "abc", "last"])
def test_course03_list_page_missing_page_is_404(client, page):
    # 공개 API와 같다. 없는 쪽을 다른 쪽으로 바꿔 보여 주지 않는다.
    for number in range(1, 8):
        make_course(slug=f"course-{number}")

    response = client.get("/", {"page": page})

    assert response.status_code == 404
    assert "찾을 수 없습니다" in html(response)


def test_course03_list_page_without_or_with_blank_page_is_first_page(client):
    for number in range(1, 8):
        make_course(slug=f"course-{number}")

    for params in ({}, {"page": ""}, {"page": "1"}):
        response = client.get("/", params)
        assert response.status_code == 200, params
        assert len(response.context["courses"]) == 6, params


def test_course03_list_page_filtered_view_missing_page_is_404(client):
    # 모집 중인 교육만 보면 한 쪽인데 주소에 둘째 쪽이 남아 있는 경우다.
    for number in range(1, 8):
        make_course(slug=f"course-{number}")
    make_course(slug="closed", application_deadline=date(2026, 3, 9))

    assert client.get("/", {"page": 2}).status_code == 200
    assert client.get("/", {"show": "open", "page": 3}).status_code == 404


def test_course03_list_page_with_no_courses_is_empty_first_page(client):
    assert client.get("/").status_code == 200
    assert client.get("/", {"show": "open"}).status_code == 200


def test_course03_list_page_has_no_pager_when_everything_fits(client):
    make_course(slug="only")

    assert "page-nav" not in html(client.get("/"))


def test_course02_list_page_shows_open_courses_before_closed_ones(client):
    # 오늘은 2026-03-10이다.
    make_course(slug="closed", title="마감된 교육", application_deadline=date(2026, 3, 9))
    make_course(slug="far", title="먼 교육", application_deadline=date(2026, 7, 1))
    make_course(slug="near", title="가까운 교육", application_deadline=date(2026, 4, 1))

    response = client.get("/")

    assert [course.slug for course, _ in response.context["courses"]] == ["near", "far", "closed"]

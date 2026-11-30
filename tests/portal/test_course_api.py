"""교육 조회 API(공개). docs/spec.md 4절, 7절."""

from datetime import date

import pytest

from courses.models import CurriculumItem
from tests.factories import make_course

pytestmark = pytest.mark.django_db

LIST_URL = "/api/v1/courses/"


def detail_url(slug):
    return f"/api/v1/courses/{slug}/"


def test_course01_list_api_shows_only_published(client):
    make_course(slug="open", title="공개 교육")
    make_course(slug="hidden", is_published=False)

    response = client.get(LIST_URL)

    assert response.status_code == 200
    assert [course["slug"] for course in response.json()] == ["open"]


def test_course01_detail_api_of_unpublished_is_404(client):
    make_course(slug="hidden", is_published=False)

    hidden = client.get(detail_url("hidden"))
    missing = client.get(detail_url("no-such-course"))

    assert hidden.status_code == 404
    assert hidden.json()["code"] == "not_found"
    assert missing.status_code == 404
    # 공개되지 않은 교육과 없는 교육의 응답이 같다. 있는지 없는지를 알려 주지 않는다.
    assert hidden.json() == missing.json()


def test_course_list_api_has_only_public_fields(client):
    make_course(
        slug="open", title="공개 교육", summary="소개", application_deadline=date(2026, 3, 31)
    )

    response = client.get(LIST_URL)

    assert response.json() == [
        {
            "slug": "open",
            "title": "공개 교육",
            "summary": "소개",
            "image": None,
            "application_deadline": "2026-03-31",
            "is_open": True,
        }
    ]


def test_course_api_gives_image_as_url(client):
    make_course(slug="open", image="courses/open.png")

    response = client.get(detail_url("open"))

    assert response.json()["image"].endswith("/media/courses/open.png")


def test_course_detail_api_has_curriculum_in_order(client):
    course = make_course(slug="open", description="긴 설명")
    CurriculumItem.objects.create(course=course, order=2, title="둘째", description="나중")
    CurriculumItem.objects.create(course=course, order=1, title="첫째", description="먼저")

    response = client.get(detail_url("open"))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "slug",
        "title",
        "summary",
        "image",
        "application_deadline",
        "is_open",
        "description",
        "curriculum",
    }
    assert body["description"] == "긴 설명"
    assert body["curriculum"] == [
        {"order": 1, "title": "첫째", "description": "먼저"},
        {"order": 2, "title": "둘째", "description": "나중"},
    ]


def test_course_api_marks_closed_course_as_not_open(client):
    # 오늘은 2026-03-10이다. 마감일 당일까지 접수하고 다음 날부터 마감이다.
    make_course(slug="closed", application_deadline=date(2026, 3, 9))
    make_course(slug="last-day", application_deadline=date(2026, 3, 10))
    make_course(slug="no-deadline")

    listed = {course["slug"]: course["is_open"] for course in client.get(LIST_URL).json()}

    assert listed == {"closed": False, "last-day": True, "no-deadline": True}
    assert client.get(detail_url("closed")).json()["is_open"] is False


def test_course_api_is_public(client):
    make_course(slug="open")

    assert client.get(LIST_URL).status_code == 200
    assert client.get(detail_url("open")).status_code == 200

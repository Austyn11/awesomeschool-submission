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
    assert [course["slug"] for course in response.json()["results"]] == ["open"]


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

    assert response.json()["results"] == [
        {
            "slug": "open",
            "title": "공개 교육",
            "summary": "소개",
            "image": None,
            "application_deadline": "2026-03-31",
            "last_contact_date": "2026-03-24",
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
        "last_contact_date",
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
    # 오늘은 2026-03-10이다. 고를 수 있는 연락 가능 날짜(마감 7일 전까지)가 남은 날까지 받는다.
    make_course(slug="closed", application_deadline=date(2026, 3, 17))
    make_course(slug="last-day", application_deadline=date(2026, 3, 18))
    make_course(slug="far", application_deadline=date(2026, 7, 1))

    listed = {
        course["slug"]: course["is_open"] for course in client.get(LIST_URL).json()["results"]
    }

    assert listed == {"closed": False, "last-day": True, "far": True}
    assert client.get(detail_url("closed")).json()["is_open"] is False


def test_course_api_is_public(client):
    make_course(slug="open")

    assert client.get(LIST_URL).status_code == 200
    assert client.get(detail_url("open")).status_code == 200


def test_course03_list_api_is_paginated_six_per_page(client):
    for number in range(1, 8):
        make_course(slug=f"course-{number}")
    make_course(slug="hidden", is_published=False)

    first = client.get(LIST_URL).json()
    second = client.get(LIST_URL, {"page": 2}).json()

    # 공개된 교육 일곱 개가 여섯 개와 한 개로 나뉜다. 순서는 등록한 순서다.
    assert first["count"] == 7
    assert [course["slug"] for course in first["results"]] == [f"course-{n}" for n in range(1, 7)]
    assert first["previous"] is None
    assert first["next"].endswith("/api/v1/courses/?page=2")
    assert [course["slug"] for course in second["results"]] == ["course-7"]
    assert second["next"] is None


@pytest.mark.parametrize("page", ["3", "0", "last", "abc"])
def test_course03_list_api_missing_page_is_404(client, page):
    make_course(slug="open")

    response = client.get(LIST_URL, {"page": page})

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_course03_list_api_ignores_page_size_parameter(client):
    for number in range(1, 8):
        make_course(slug=f"course-{number}")

    body = client.get(LIST_URL, {"page_size": 100}).json()

    assert len(body["results"]) == 6


def test_course02_list_api_uses_the_same_order_as_the_page(client):
    # 오늘은 2026-03-10이다. 모집 중인 교육이 먼저이고 마감이 가까운 순서다.
    make_course(slug="closed", application_deadline=date(2026, 3, 9))
    make_course(slug="far", application_deadline=date(2026, 7, 1))
    make_course(slug="near", application_deadline=date(2026, 4, 1))

    slugs = [course["slug"] for course in client.get(LIST_URL).json()["results"]]

    assert slugs == ["near", "far", "closed"]

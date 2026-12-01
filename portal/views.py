"""포털의 화면. 페이지를 그리는 뷰는 조회만 한다.

신청의 제출은 JavaScript가 공개 접수 API를 부른다(static/portal/application-form.js).
화면은 API를 거치지 않고 교육을 직접 읽는다. 같은 프로세스에서 HTTP로 돌아갈 이유가 없다.
"""

from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.core.paginator import InvalidPage, Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from courses.models import COURSES_PER_PAGE, Course

# 교육 목록에서 고르는 보기. 빈 값이 전체 보기다.
SHOW_OPEN = "open"
SHOW_CHOICES = (("", "전체 보기"), (SHOW_OPEN, "모집 중인 교육만"))


def _list_url(show: str, page_number: int) -> str:
    """교육 목록의 주소. 전체 보기와 첫 페이지는 주소에 적지 않는다."""
    query = {}
    if show:
        query["show"] = show
    if page_number > 1:
        query["page"] = page_number
    base = reverse("portal:course-list")
    return f"{base}?{urlencode(query)}" if query else base


class CourseListPageView(View):
    def get(self, request):
        today = timezone.localdate()
        # 모르는 값은 전체 보기로 본다. 주소를 손으로 고쳐도 빈 화면이 되지 않는다.
        show = SHOW_OPEN if request.GET.get("show") == SHOW_OPEN else ""
        queryset = Course.objects.published().in_list_order(today)
        if show == SHOW_OPEN:
            queryset = queryset.open_on(today)
        # 없는 쪽은 404다. 공개 API와 같다. 다른 쪽으로 바꿔 보여 주지 않는다.
        try:
            page = Paginator(queryset, COURSES_PER_PAGE).page(request.GET.get("page") or 1)
        except InvalidPage:
            raise Http404 from None
        courses = [(course, course.is_open_on(today)) for course in page.object_list]
        context = {
            "courses": courses,
            "show": show,
            "show_choices": SHOW_CHOICES,
            "page": page,
            # 페이지를 옮겨도 고른 보기를 가지고 간다.
            "previous_url": _list_url(show, page.previous_page_number())
            if page.has_previous()
            else None,
            "next_url": _list_url(show, page.next_page_number()) if page.has_next() else None,
        }
        return render(request, "portal/course_list.html", context)


class CourseDetailPageView(View):
    def get(self, request, slug):
        # 공개되지 않은 교육의 주소는 없는 주소와 같은 404다.
        course = get_object_or_404(Course.objects.published(), slug=slug)
        today = timezone.localdate()
        context = {
            "course": course,
            "curriculum": course.curriculum_items.all(),
            "is_open": course.is_open_on(today),
            # 날짜 입력란의 min과 max다. 화면의 편의이고 검증은 서비스가 한다.
            "min_contact_date": today + timedelta(days=1),
            "max_contact_date": course.last_contact_date(),
            "contact_date_gap_days": settings.CONTACT_DATE_DEADLINE_GAP_DAYS,
        }
        return render(request, "portal/course_detail.html", context)

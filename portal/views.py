"""포털의 화면. 페이지를 그리는 뷰는 조회만 한다.

신청의 제출은 JavaScript가 공개 접수 API를 부른다(static/portal/application-form.js).
화면은 API를 거치지 않고 교육을 직접 읽는다. 같은 프로세스에서 HTTP로 돌아갈 이유가 없다.
"""

from datetime import timedelta

from django.conf import settings
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views import View

from courses.models import Course


class CourseListPageView(View):
    def get(self, request):
        today = timezone.localdate()
        courses = [(course, course.is_open_on(today)) for course in Course.objects.published()]
        return render(request, "portal/course_list.html", {"courses": courses})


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
            "max_contact_date": today + timedelta(days=settings.CONTACT_DATE_MAX_DAYS),
            "contact_date_max_days": settings.CONTACT_DATE_MAX_DAYS,
        }
        return render(request, "portal/course_detail.html", context)

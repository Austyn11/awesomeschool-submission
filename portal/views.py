"""포털의 화면. 페이지를 그리는 뷰는 조회만 한다.

신청의 제출은 JavaScript가 공개 접수 API를 부른다(static/portal/application-form.js).
화면은 API를 거치지 않고 교육을 직접 읽는다. 같은 프로세스에서 HTTP로 돌아갈 이유가 없다.
"""

from django.http import HttpResponse
from django.shortcuts import render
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
        return HttpResponse(status=501)

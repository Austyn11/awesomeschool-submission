"""포털의 화면. 페이지를 그리는 뷰는 조회만 한다.

자리만 있다. A 갈래가 내용을 채운다. 클래스 이름과 주소의 이름은 바꾸지 않는다.
"""

from django.http import HttpResponse
from django.views import View


class CourseListPageView(View):
    def get(self, request):
        return HttpResponse(status=501)


class CourseDetailPageView(View):
    def get(self, request, slug):
        return HttpResponse(status=501)

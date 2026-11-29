"""관리자 화면. 페이지를 그리는 뷰는 조회만 한다.

자리만 있다. B 갈래가 내용을 채운다. 클래스 이름과 주소의 이름은 바꾸지 않는다.
"""

from django.http import HttpResponse
from django.shortcuts import render
from django.views import View

from accounts.access import StaffRequiredMixin


class ApplicationListPageView(StaffRequiredMixin, View):
    def get(self, request):
        return render(request, "backoffice/application_list.html")


class ApplicationDetailPageView(StaffRequiredMixin, View):
    def get(self, request, pk):
        return HttpResponse(status=501)

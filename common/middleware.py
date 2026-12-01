import uuid

from django.conf import settings
from django.http import HttpResponse

from .logs import request_id_var


class HealthCheckMiddleware:
    """애플리케이션까지 닿는 가벼운 상태 확인.

    로드밸런서와 컨테이너는 허용 호스트에 없는 이름으로 부른다. 그래서 미들웨어의 맨 앞에
    두고, 호스트를 검사하는 request.get_host()를 부르기 전에 답한다. DB를 보지 않는다.
    """

    PATH = "/healthz"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == self.PATH and request.method in ("GET", "HEAD"):
            return HttpResponse("ok", content_type="text/plain")
        return self.get_response(request)


class RequestIdMiddleware:
    """요청마다 번호를 붙인다. 로그와 응답(X-Request-ID)에 같은 번호가 실린다.

    오류 로그에는 신청자의 값을 쓰지 않는다. 어느 요청이었는지는 이 번호로 찾는다.
    밖에서 온 번호는 쓰지 않는다. 로그에 그대로 찍히기 때문이다.
    """

    HEADER = "X-Request-ID"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = uuid.uuid4().hex[:12]
        token = request_id_var.set(request.request_id)
        try:
            response = self.get_response(request)
        finally:
            request_id_var.reset(token)
        response[self.HEADER] = request.request_id
        return response


class StaffNoStoreMiddleware:
    """담당자 화면과 담당자 전용 API의 응답을 브라우저가 저장하지 않게 한다.

    신청자의 이름, 이메일, 주소가 든 응답이다. 로그아웃한 뒤 뒤로 가기를 눌러도 다시 보이지
    않게 한다. 로그인 화면과 거절하는 응답(302, 403)에도 붙인다. 주소로만 가르는 편이
    빠뜨릴 일이 없다. 공개 화면, 공개 API, 정적 파일은 건드리지 않는다.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.prefixes = tuple(settings.NO_STORE_PATH_PREFIXES)

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(self.prefixes):
            response["Cache-Control"] = "no-store"
        return response

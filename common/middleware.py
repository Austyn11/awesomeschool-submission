from django.http import HttpResponse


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

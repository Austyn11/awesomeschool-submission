"""잡히지 않은 오류의 응답(docs/spec.md 7절 "오류 응답")."""

from django.http import JsonResponse
from django.shortcuts import render

from .logs import NO_REQUEST

SERVER_ERROR_MESSAGE = (
    "일시적인 오류가 발생했습니다. 잠시 뒤 다시 시도해 주세요. "
    "계속되면 문의 번호 {request_id}를 알려 주세요."
)


def server_error(request):
    """500. 오류의 내용을 보여 주지 않고 요청 번호만 준다. 그 번호로 로그를 찾는다."""
    request_id = getattr(request, "request_id", NO_REQUEST)
    message = SERVER_ERROR_MESSAGE.format(request_id=request_id)
    if request.path.startswith("/api/"):
        body = {"code": "server_error", "message": message, "request_id": request_id}
        return JsonResponse(body, status=500)
    return render(request, "500.html", {"request_id": request_id}, status=500)

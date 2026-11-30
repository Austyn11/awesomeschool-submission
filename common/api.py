"""예외를 API 응답으로 바꾸는 공통 처리(docs/spec.md 7절 "오류 응답").

본문의 모양은 둘이다. 400은 {"errors": {입력란: [문구]}}, 그 밖은 {"code", "message"}.
"""

from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404, JsonResponse
from django.views.csrf import csrf_failure as default_csrf_failure
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import set_rollback

from .errors import NON_FIELD, Conflict, ValidationFailed

NOT_FOUND_MESSAGE = "요청한 데이터를 찾을 수 없습니다."
FORBIDDEN_MESSAGE = "로그인한 담당자만 쓸 수 있습니다."
CSRF_FAILED_MESSAGE = "보안 확인에 실패했습니다. 페이지를 새로 고친 뒤 다시 시도해 주세요."
THROTTLED_MESSAGE = "요청이 너무 많습니다. 잠시 뒤 다시 시도해 주세요."


def _respond(body: dict, code: int, headers: dict | None = None) -> Response:
    set_rollback()
    return Response(body, status=code, headers=headers)


def exception_handler(exc: Exception, context: dict) -> Response | None:
    if isinstance(exc, ValidationFailed):
        return _respond({"errors": exc.errors}, status.HTTP_400_BAD_REQUEST)

    if isinstance(exc, Conflict):
        body = {"code": exc.code, "message": exc.message, **exc.extra}
        return _respond(body, status.HTTP_409_CONFLICT)

    if isinstance(exc, exceptions.ValidationError):
        detail = exc.detail
        errors = detail if isinstance(detail, dict) else {NON_FIELD: detail}
        return _respond({"errors": errors}, status.HTTP_400_BAD_REQUEST)

    if isinstance(exc, exceptions.ParseError):
        # 본문을 읽지 못한 요청도 400이다. 다른 400과 같은 모양으로 답한다.
        return _respond({"errors": {NON_FIELD: [str(exc.detail)]}}, status.HTTP_400_BAD_REQUEST)

    if isinstance(exc, (ObjectDoesNotExist, Http404, exceptions.NotFound)):
        body = {"code": "not_found", "message": NOT_FOUND_MESSAGE}
        return _respond(body, status.HTTP_404_NOT_FOUND)

    if _is_csrf_failure(exc):
        body = {"code": "csrf_failed", "message": CSRF_FAILED_MESSAGE}
        return _respond(body, status.HTTP_403_FORBIDDEN)

    if isinstance(
        exc,
        (
            DjangoPermissionDenied,
            exceptions.NotAuthenticated,
            exceptions.AuthenticationFailed,
            exceptions.PermissionDenied,
        ),
    ):
        body = {"code": "forbidden", "message": FORBIDDEN_MESSAGE}
        return _respond(body, status.HTTP_403_FORBIDDEN)

    if isinstance(exc, exceptions.Throttled):
        headers = {"Retry-After": str(int(exc.wait))} if exc.wait else None
        body = {"code": "throttled", "message": THROTTLED_MESSAGE}
        return _respond(body, status.HTTP_429_TOO_MANY_REQUESTS, headers)

    if isinstance(exc, exceptions.APIException):
        body = {"code": exc.default_code, "message": str(exc.detail)}
        return _respond(body, exc.status_code)

    return None


def _is_csrf_failure(exc: Exception) -> bool:
    """로그인한 요청의 CSRF 실패인가.

    DRF의 세션 인증은 로그인한 요청의 CSRF를 직접 검사하고, 실패를 따로 구분되는 예외가
    아니라 문구가 "CSRF Failed"로 시작하는 PermissionDenied로 올린다. 문구로 가려낸다.
    """
    return isinstance(exc, exceptions.PermissionDenied) and str(exc.detail).startswith(
        "CSRF Failed"
    )


def csrf_failure(request, reason=""):
    """CSRF 검사에 걸린 요청의 응답(설정의 CSRF_FAILURE_VIEW).

    API의 주소면 다른 403과 같은 모양의 본문으로 답한다. 코드와 문구는 권한 없음과 따로
    둔다. 비회원인 신청자도 보는 응답이고, 할 일(새로 고침)이 다르기 때문이다. 비회원이 쓰는 API는 DRF의 세션 인증이
    CSRF를 보지 않아 뷰가 csrf_protect를 따로 거는데, 그 실패는 DRF의 예외 처리를 거치지
    않고 여기로 온다. 로그인한 요청의 실패는 DRF가 올리고 exception_handler가 같은 본문으로
    바꾼다. 화면의 주소는 Django의 기본 응답을 쓴다.
    """
    if request.path.startswith("/api/"):
        body = {"code": "csrf_failed", "message": CSRF_FAILED_MESSAGE}
        return JsonResponse(body, status=403)
    return default_csrf_failure(request, reason=reason)

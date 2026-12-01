"""로그인 화면. Django의 인증 뷰에 실패 횟수의 제한을 더한다(docs/spec.md 3절)."""

import logging

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from rest_framework.throttling import BaseThrottle

logger = logging.getLogger(__name__)

THROTTLED_MESSAGE = "로그인 시도가 너무 많습니다. 잠시 뒤 다시 시도해 주세요."
CACHE_KEY = "login-failures:{ident}"


def _ident(request) -> str:
    """요청자의 주소. 신청 접수의 요청 수 제한과 같은 방법으로 구한다(NUM_PROXIES를 따른다)."""
    return BaseThrottle().get_ident(request)


def login_failures(request) -> int:
    return cache.get(CACHE_KEY.format(ident=_ident(request)), 0)


def count_login_failure(request) -> None:
    """실패 한 번을 센다. 첫 실패부터 정해진 시간이 지나면 처음부터 다시 센다."""
    key = CACHE_KEY.format(ident=_ident(request))
    # add는 값이 없을 때만 넣는다. 만료 시각은 첫 실패가 정하고 그 뒤의 실패가 늘리지 않는다.
    cache.add(key, 0, timeout=settings.LOGIN_FAILURE_WINDOW_SECONDS)
    try:
        cache.incr(key)
    except ValueError:
        # add와 incr 사이에 만료됐다. 이번 실패를 첫 실패로 센다.
        cache.set(key, 1, timeout=settings.LOGIN_FAILURE_WINDOW_SECONDS)


class LoginView(auth_views.LoginView):
    """한 주소에서 실패가 한도에 닿으면 그 뒤의 시도를 받지 않는다.

    - 실패한 시도만 센다. 성공한 로그인은 세지 않고, 세던 값을 지우지도 않는다. 지우면
      대입하는 쪽이 자기 계정으로 한 번 로그인해 한도를 되돌릴 수 있다.
    - 막힌 요청은 비밀번호를 검사하지 않는다. 맞는 값인지 가려낼 수 없다.
    - 캐시가 프로세스 안의 메모리라 Gunicorn 워커마다 따로 센다. 워커가 둘이면 실제 상한은
      한도의 1배에서 2배 사이다. 여러 주소에서 나눠 하는 대입은 막지 못한다.
    - 로그에는 주소와 이메일을 쓰지 않는다.
    """

    def post(self, request, *args, **kwargs):
        if login_failures(request) >= settings.LOGIN_FAILURE_LIMIT:
            logger.warning("login refused: too many failures")
            # 입력을 검사하지 않은 빈 폼으로 화면을 다시 그린다.
            form = self.get_form_class()(request)
            context = self.get_context_data(form=form, throttle_message=THROTTLED_MESSAGE)
            return self.render_to_response(context, status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        count_login_failure(self.request)
        return super().form_invalid(form)

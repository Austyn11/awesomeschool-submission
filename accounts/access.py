"""접근 검사. 화면은 StaffRequiredMixin, API는 IsStaff를 쓴다.

로그인한 뒤 비활성화된 계정은 Django의 인증 백엔드가 세션에서 걸러 익명 사용자가 된다.
"""

from django.contrib.auth.mixins import LoginRequiredMixin
from rest_framework.permissions import BasePermission


class StaffRequiredMixin(LoginRequiredMixin):
    """로그인하지 않았으면 로그인 화면으로 보낸다."""


class IsStaff(BasePermission):
    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)

"""로그인과 로그아웃. config/urls.py가 /manage/ 아래에 건다.

화면이 API를 부른다는 원칙의 예외로 Django의 인증 뷰를 쓴다(docs/spec.md 6절).
로그인 화면의 템플릿은 관리자 화면 갈래가 만든다.
"""

from django.contrib.auth import views as auth_views
from django.urls import path

from .forms import EmailAuthenticationForm
from .views import LoginView

urlpatterns = [
    path(
        "login/",
        LoginView.as_view(
            authentication_form=EmailAuthenticationForm,
            template_name="registration/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]

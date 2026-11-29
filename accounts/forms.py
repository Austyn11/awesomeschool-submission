from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

# 틀린 이메일, 틀린 비밀번호, 비활성 계정을 구분하지 않는다(docs/spec.md 3절).
LOGIN_ERROR = "이메일 또는 비밀번호가 올바르지 않습니다"


class EmailAuthenticationForm(AuthenticationForm):
    error_messages = {"invalid_login": LOGIN_ERROR, "inactive": LOGIN_ERROR}

    def clean_username(self) -> str:
        return self.cleaned_data["username"].strip().lower()

    def get_invalid_login_error(self) -> ValidationError:
        return ValidationError(LOGIN_ERROR, code="invalid_login")

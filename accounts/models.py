from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


class UserManager(BaseUserManager):
    def create_user(self, email: str, password: str | None = None, *, name: str = "", **extra):
        user = self.model(email=normalize_email(email), name=name, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def get_by_natural_key(self, email: str):
        return self.get(email=normalize_email(email))


class User(AbstractBaseUser):
    """담당자 계정. 활성 계정이면 담당자다. 역할 구분이 없다(docs/spec.md 3절).

    계정은 지우지 않고 비활성화한다. 상태 이력과 안내 기록이 누가 했는지를 가리킨다.
    """

    email = models.EmailField("이메일", unique=True)
    name = models.CharField("이름", max_length=100, blank=True)
    is_active = models.BooleanField("활성", default=True)
    created_at = models.DateTimeField("만든 시각", auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(email=Lower("email")), name="accounts_user_email_lowercase"
            ),
        ]

    def __str__(self) -> str:
        return self.name or f"담당자 {self.pk}"

    def save(self, *args, **kwargs):
        self.email = normalize_email(self.email)
        super().save(*args, **kwargs)

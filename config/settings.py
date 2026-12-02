"""설정 전체. 환경에 따라 달라지는 값은 환경변수로 받는다(.env.example)."""

import os
import re
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_str(name: str, default: str = "") -> str:
    value = os.environ.get(name, "")
    return value if value != "" else default


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name, "")
    if value == "":
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name}은 숫자여야 합니다.") from exc


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in env_str(name, default).split(",") if item.strip()]


def database_name_for_tests(base_dir: Path) -> str:
    """작업 폴더마다 다른 테스트 DB 이름. 여러 갈래가 동시에 테스트를 돌려도 겹치지 않는다."""
    slug = re.sub(r"[^a-z0-9]+", "_", base_dir.name.lower()).strip("_")
    return f"test_{slug}"[:63]


# 기본값을 두지 않는다. 이 값으로 세션 쿠키에 서명하므로, 값을 아는 사람은 담당자의
# 세션을 만들어 낼 수 있다. 저장소에 적힌 기본값으로 조용히 뜨느니 시작하지 않는다.
# 로컬 실행은 compose.yaml이, 호스트의 명령은 Makefile이 개발용 값을 넘긴다.
SECRET_KEY = env_str("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY가 비어 있습니다. 운영에서는 임의의 긴 값을 환경변수로 줍니다. "
        "로컬에서는 make 명령이나 docker compose로 실행하면 개발용 값이 들어갑니다."
    )
DEBUG = env_bool("DJANGO_DEBUG")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
# API의 CSRF 실패도 다른 403과 같은 모양의 본문으로 답한다.
CSRF_FAILURE_VIEW = "common.api.csrf_failure"

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "common",
    "accounts",
    "courses",
    "notifications",
    "applications",
    "exports",
    "portal",
    "backoffice",
    "demo",
]

MIDDLEWARE = [
    # 허용 호스트 검사보다 먼저 답해야 하므로 맨 앞에 둔다.
    "common.middleware.HealthCheckMiddleware",
    "common.middleware.RequestIdMiddleware",
    "common.middleware.StaffNoStoreMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# 브라우저가 응답을 저장하지 않게 하는 주소. 담당자 화면과 담당자 전용 API다.
NO_STORE_PATH_PREFIXES = ["/manage/", "/api/v1/manage/", "/api/v1/exports/"]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env_str("POSTGRES_DB", "awesomeschool"),
        "USER": env_str("POSTGRES_USER", "awesomeschool"),
        "PASSWORD": env_str("POSTGRES_PASSWORD", "awesomeschool"),
        "HOST": env_str("POSTGRES_HOST", "localhost"),
        # 컨테이너의 DB가 이 컴퓨터에 여는 포트의 기본값과 같다(compose.yaml).
        "PORT": env_int("POSTGRES_PORT", 54329),
        # 연결을 요청마다 새로 맺지 않는다. 연결 수의 근거는 docker/gunicorn.conf.py에 있다.
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "TEST": {"NAME": database_name_for_tests(BASE_DIR)},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "/manage/login/"
LOGIN_REDIRECT_URL = "/manage/"
LOGOUT_REDIRECT_URL = "/manage/login/"

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "common.api.exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    # 권한을 적지 않은 API는 담당자 전용이다. 공개 API는 뷰가 AllowAny를 명시한다.
    "DEFAULT_PERMISSION_CLASSES": ["accounts.access.IsStaff"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Nginx 한 대 뒤에 있다. 요청 수 제한이 Nginx가 아니라 요청자의 주소를 세게 한다.
    "NUM_PROXIES": env_int("NUM_PROXIES", 1),
}

# API 문서의 열거형 이름. 문서 도구는 입력란의 이름으로 열거형의 이름을 짓는데, 신청과
# 내보내기 기록이 둘 다 status라는 이름으로 다른 값의 묶음을 내서 이름이 겹친다.
SPECTACULAR_SETTINGS = {
    "TITLE": "교육 신청 관리 API",
    "VERSION": "1.0.0",
    "DESCRIPTION": (
        "교육 조회와 신청 접수는 누구나 쓴다. 신청 관리와 내보내기는 로그인한 담당자만 쓴다"
        "(세션 인증, CSRF 보호). 오류의 본문은 두 모양이다. "
        "400은 errors 아래에 입력란별 문구 목록, 그 밖은 code와 message다."
    ),
    # 문서 화면의 스크립트는 버전을 고정한다. 평가하는 날에 다른 버전이 받아지지 않게 한다.
    "SWAGGER_UI_DIST": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14",
    "SWAGGER_UI_FAVICON_HREF": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/favicon-32x32.png",
    "ENUM_NAME_OVERRIDES": {
        "ApplicationStatusEnum": "applications.models.Application.Status",
        "ExportJobStatusEnum": "exports.models.ExportJob.Status",
    },
}

# 메일. 로컬은 Mailpit, 운영은 SES다. 메일 서버 호출에는 타임아웃을 건다.
# 계정을 주지 않으면 로그인 없이 보낸다(Mailpit). 실제 메일 서버는 계정과 암호화를 요구한다.
EMAIL_HOST = env_str("EMAIL_HOST", "localhost")
EMAIL_PORT = env_int("EMAIL_PORT", 1025)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS")
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD")
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "no-reply@example.com")

# Celery. 큐에는 지금 보낼 것만 들어간다. 예약은 DB의 기록이다.
CELERY_BROKER_URL = env_str("REDIS_URL", "redis://localhost:6379/0")
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_IGNORE_RESULT = True
# Redis가 멈춰 있을 때 요청을 붙잡고 있지 않도록 바로 실패하게 한다.
CELERY_TASK_PUBLISH_RETRY = False
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 3, "socket_timeout": 3}
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

# 로그인 실패의 제한. 한 주소에서 이 시간 안에 이만큼 실패하면 그 뒤의 시도를 받지 않는다.
# 워커마다 따로 센다(accounts/views.py).
LOGIN_FAILURE_LIMIT = 10
LOGIN_FAILURE_WINDOW_SECONDS = 600

# 업무 설정
# 연락 가능 날짜는 교육의 모집 마감일에서 이만큼 앞선 날까지 고를 수 있다.
CONTACT_DATE_DEADLINE_GAP_DAYS = 7
CONTACT_NOTICE_SEND_HOUR = 8
CONTACT_NOTICE_MAX_ATTEMPTS = 3
# 실패한 시도 뒤에 다시 시도하기까지 두는 최소 간격. 정기 실행의 주기(10분)보다 짧게 둔다.
# 주기와 같으면 몇 초 차이로 다음 실행을 놓쳐 간격이 20분이 된다. 평소의 간격은 주기가
# 정하고, 이 값은 밀린 작업이 한꺼번에 돌 때 시도가 연달아 세어지는 것을 막는다.
CONTACT_NOTICE_RETRY_MINUTES = 5
SHEETS_EXPORT_MAX_ROWS = 2000
# 시작한 지 이만큼 지난 실행중 기록은 멈춘 것으로 본다. 내보내기의 마감(25초)과 Nginx가 응답을 기다리는 시간(35초)보다 넉넉히 길다.
EXPORT_STALE_MINUTES = 2
# 캐시가 프로세스 안의 메모리라 Gunicorn 워커마다 따로 센다. 워커가 둘이면 한 IP의 상한은 100건에서 200건 사이다.
APPLICATION_THROTTLE_RATE = "100/hour"
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {"application_create": APPLICATION_THROTTLE_RATE}
GOOGLE_SHEETS_SPREADSHEET_ID = env_str("GOOGLE_SHEETS_SPREADSHEET_ID")
GOOGLE_SERVICE_ACCOUNT_FILE = env_str("GOOGLE_SERVICE_ACCOUNT_FILE")

# 예외의 문구를 로그에 쓰지 않는다. 문구에는 신청자의 값이 들어 있을 수 있다(common/logs.py).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "common.logs.RequestIdFilter"},
    },
    "formatters": {
        "plain": {
            "()": "common.logs.SafeFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "plain",
            "filters": ["request_id"],
        },
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}

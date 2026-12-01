# 0단계 상세 계획

> **뒤에 바뀐 것**: CSV 내려받기는 구현했다가 뺐다. 과제가 요구한 내보내기는 Google Sheets이고, 내보내는 길을 하나만 두기로 했다. 아래에서 CSV를 다루는 곳(`exports/csv.py`, `ApplicationCsvExportView`, `export.csv` 주소, `test_csv`)은 지금의 코드에 없다. 지금의 규칙은 `docs/spec.md` 10절이다.

`docs/plan.md` 4절의 작업 16개를 파일, 함수의 모양, 테스트 이름까지 내려 적은 문서다. 규칙의 원문은 `docs/spec.md`에, 원칙은 `AGENTS.md`에 있고 여기서는 절과 식별자로 가리킨다.

- **목표**: 갈래 A~F가 서로를 부르지 않고 이 단계의 함수만 불러 동시에 진행할 수 있도록, 모델과 업무 규칙(서비스, 조회 함수), 주소의 자리, 실행 환경, 하네스를 끝까지 만든다.
- **브랜치**: `feat/foundation`
- **기술**: Python 3.13, Django 5.2, DRF, drf-spectacular, PostgreSQL 17, Celery, Redis, uv, pytest, pytest-django, time-machine, ruff, import-linter
- **상태**: 구현 완료. 풀 리퀘스트 1번에서 검토 대기. 계획과 달라진 곳은 맨 아래 "구현하면서 달라진 것"에 있다.

실행하는 쪽(사람이든 에이전트든)은 작업을 번호 순서로 하나씩 한다. 작업 안의 체크 항목(`- [ ]`)이 진행 표시다.

## 검토에서 정할 것

기준 문서에 없거나 기준 문서와 다르게 잡은 결정이다. 구현 전에 여기부터 확인한다. 업무 규칙인 것(D2, D3, D4)과 원칙의 예외(D7)는 구현 전에 `docs/spec.md`와 `AGENTS.md`에 먼저 적었다. 테스트는 그 원문을 가리킨다. 구조와 이름에 관한 나머지는 16번에서 `docs/plan.md`에 옮긴다.

| 번호 | 결정 | 이유 | 기준 문서와의 차이 |
|---|---|---|---|
| D1 | `compose.yaml`을 1번에서 `db` 서비스만으로 먼저 만들고, 14번에서 나머지를 채운다 | 3번부터 테스트가 PostgreSQL을 쓴다 | plan 4절은 `compose.yaml`을 14번에 둔다 |
| D2 | API 오류 본문의 모양. 400은 `{"errors": {"<입력란>": ["문구"]}}`, 그 밖은 `{"code": "...", "message": "..."}`(409는 여기에 부가 값이 붙는다). 입력란에 속하지 않는 오류의 키는 `non_field_errors` | spec 7절은 "입력란 이름별 문구 목록", "오류 코드와 문구"까지만 정한다. DRF의 기본 모양과 서비스 예외의 모양을 하나로 맞춘다 | **확정.** spec 7절 "오류 응답"에 적었다 |
| D3 | 수동 요청은 **지금의 연락 가능 날짜에 대기 중인 자동 예약을 날짜와 무관하게 취소**한다. 그 날짜에 수동 기록(대기, 발송 완료, 실패)이 하나라도 있으면 `_sync_contact_notice`는 그 날짜의 자동 예약을 만들지도 되살리지도 않는다 | 당일 아침에 수동으로 누르면 자동과 수동이 둘 다 나간다. 수동 발송 뒤 이름만 고쳐도 취소된 예약이 되살아나 두 번 나간다 | **확정.** "수동으로 한 번 손댄 날짜는 끝까지 담당자의 몫"으로 spec 8절의 "수동 발송"과 "신청이 바뀌었을 때의 예약"에 적었다 |
| D4 | "이미 보낸 신청"(`notice_already_sent`)은 **지금의 연락 가능 날짜**에 발송 완료 기록이 있는 신청이다. 하루 한도는 그 신청의 수동 기록을 생성 시각의 한국 날짜로 세고, 결과(성공, 실패)를 가리지 않는다 | 안내의 상태(`sent`)와 같은 기준을 쓴다 | **확정.** spec 8절 "수동 발송"에 적었다 |
| D5 | 안내의 상태를 SQL 주석 하나(`with_notice_state`)로 계산한다. `notice_state()`와 `mail` 필터가 같은 식을 쓴다 | 값과 필터를 따로 구현하면 어긋난다(MAIL-06). 목록에서 행마다 쿼리를 내지 않는다 | plan 3절의 함수 표에 없는 공개 이름이 생긴다(D6) |
| D6 | plan 3절의 표에 없는 공개 이름: `selectors.with_notice_state`, `selectors.ORDERING_CHOICES`, 주석 `notice_state_value`·`notice_error_kind`, `models.failure_tone_of`, `services.ManualNoticesResult`, `Course.objects.published()` | 갈래가 필요로 한다(B의 목록과 실패의 종류, A의 교육 조회). 자기 폴더에 비슷한 것을 만들지 않게 한다 | plan 3절에 추가 |
| D7 | `list_applications(filters)`는 주소의 쿼리 문자열 값(문자열)을 그대로 받고 스스로 검증한다. 잘못된 정렬, 안내 조건, 상태, 날짜는 `ValidationFailed`다 | 화면, 목록 API, CSV, Sheets가 같은 해석을 쓴다. 뷰마다 해석하면 경로별로 달라진다 | **확정.** "입력 형식의 검증은 시리얼라이저에"의 예외다. `AGENTS.md`의 "업무 규칙의 위치"와 `start-track` 5절에 예외로 적었다 |
| D8 | `Course.is_open_on(날짜)`는 마감일만 본다. 공개 여부는 따로 본다 | 오류가 서로 다르다(공개되지 않음은 교육 입력란, 마감은 입력란 밖). 마감된 교육의 소개 페이지는 열린다 | plan 3절을 구체화 |
| D9 | `User`는 `AbstractBaseUser`만 상속한다. `PermissionsMixin`, `is_staff`, `is_superuser`가 없다 | 역할 구분과 Django admin이 없다(spec 2절) | 없음 |
| D10 | DB 제약 추가: 신청마다 대기 중인 수동 기록은 하나(부분 고유), 이메일은 소문자(검사 제약, `User`와 `Application`) | 서비스의 검사를 DB가 한 번 더 막는다 | plan 3절의 모델 표에 추가 |
| D11 | 0단계가 갈래의 담당 경로에 자리 파일을 만든다: 뷰와 주소 파일의 뼈대, `templates/exports/_panel.html`(빈 조각), `tests/<폴더>/__init__.py`, `tests/notifications/pending_tasks.txt`, `tests/exports/pending_tasks.txt` | 주소와 이름을 0단계가 정한다. B가 D보다 먼저 합쳐지므로 조각 파일이 있어야 한다 | 없음(plan 4절 12번의 범위) |
| D12 | `docker/init.sh`는 `seed_demo` 명령이 있을 때만 실행한다. E를 합칠 때 이 확인을 지운다 | E가 합쳐지기 전에도 14번의 실행 확인을 할 수 있어야 한다 | 없음 |
| D13 | 원격 저장소 `origin`(`github.com/Austyn11/awesomeschool-submission`)을 연결했다. 15번에서 `main`과 `feat/foundation`을 올리고 풀 리퀘스트를 열어 CI의 통과를 확인한다 | plan 4절 15번의 확인이 "풀 리퀘스트에서 통과"다 | **확정.** 차이 없음 |
| D14 | `make db`, `make migrate` 명령을 추가한다. ruff는 `E501`(줄 길이)을 끈다 | 테스트 전에 DB만 띄우는 명령이 필요하다. 한글은 폭을 2로 세어 기존 스크립트가 100자를 넘는다. 줄 길이는 형식 도구가 맞춘다 | `AGENTS.md`의 명령 표에 추가(16번) |

## 공통 약속

모든 작업에 적용된다.

- **순서**: 테스트를 먼저 쓰고, 실행해 실패를 본 뒤, 통과할 만큼 구현한다. 작업의 끝에 `make check`를 통과시키고 커밋한다. 설정 파일, Docker, CI처럼 테스트가 없는 것은 "확인"에 적힌 명령으로 본다.
- **커밋**: `종류: 한국어 요약`. 본문에 이유와 규칙 식별자. 작업 하나가 커밋 하나 이상이다. `main`에 커밋하지 않는다.
- **테스트 이름**: 규칙을 확인하는 테스트는 `test_<식별자 소문자>_`로 시작한다(`test_app01_...`). 그 밖의 테스트 이름은 `test_<영문자><숫자 두 자리>_` 꼴로 시작하지 않는다(`make harness-check`가 식별자로 읽는다).
- **테스트 파일 이름**: 저장소 전체에서 겹치지 않게 짓는다. `scripts/check_harness.py`가 파일 이름만으로 찾는다.
- **시각**: "오늘"은 `timezone.localdate()`. 테스트는 `time_machine.travel(..., tick=False)`로 한국 시간을 고정한다. 아래 표의 예시 시각은 모두 한국 시간이다.
- **로그**: 로거는 `logging.getLogger(__name__)`. 신청 번호와 담당자 번호만 쓴다. 이름, 이메일, 주소를 쓰지 않는다.
- **서비스의 입력**: 서비스는 자료형이 맞는 값을 받는다(날짜는 `date`). 길이, 빈 값, 이메일 형식은 시리얼라이저가 본다.
- **상태 값**(DB에 저장되는 문자열):

| 대상 | 값 |
|---|---|
| `Application.Status` | `received` 접수, `reviewing` 확인중, `completed` 완료 |
| `ContactNotice.Kind` | `auto` 자동, `manual` 수동 |
| `ContactNotice.Status` | `pending` 대기, `sent` 발송 완료, `failed` 실패, `canceled` 취소 |
| `ExportJob.Status` | `queued` 대기, `running` 실행중, `succeeded` 완료, `failed` 실패 |
| 안내의 상태 | `sent`, `due_today`, `scheduled`, `failed`, `none`, `missed` |

- **오류 문구**(서비스가 던지는 것):

| 상황 | 예외 | 키 또는 코드 | 문구 |
|---|---|---|---|
| 없거나 공개되지 않은 교육 | `ValidationFailed` | `course` | 신청할 수 없는 교육입니다. |
| 마감된 교육 | `ValidationFailed` | `non_field_errors` | 모집이 마감된 교육입니다. |
| 동의 누락 | `ValidationFailed` | `consented` | 개인정보 수집·이용에 동의해 주세요. |
| 오늘이나 과거의 날짜 | `ValidationFailed` | `contact_date` | 연락 가능 날짜는 내일 이후로 선택해 주세요. |
| 중복 신청 | `ValidationFailed` | `email` | 이미 이 교육에 신청한 이메일입니다. |
| 허용되지 않은 정렬 | `ValidationFailed` | `ordering` | 지원하지 않는 정렬입니다. |
| 알 수 없는 안내 조건 | `ValidationFailed` | `mail` | 지원하지 않는 안내 조건입니다. |
| 알 수 없는 상태 | `ValidationFailed` | `status` | 지원하지 않는 상태입니다. |
| 날짜 형식 오류 | `ValidationFailed` | `contact_date_from`, `contact_date_to` | 날짜 형식이 올바르지 않습니다. |
| 여러 건 발송의 건수 초과 | `ValidationFailed` | `application_ids` | 한 번에 100건까지 요청할 수 있습니다. |
| 보내는 중인 수동 요청 | `Conflict` | `notice_pending` | 보내는 중인 안내가 있습니다. |
| 이미 보냈는데 확인이 없음 | `Conflict` | `notice_already_sent` | 이미 안내를 보낸 신청입니다. 다시 보내려면 확인해 주세요. |
| 하루 한도 초과 | `Conflict` | `notice_limit` | 오늘은 더 보낼 수 없습니다. 한 신청에 하루 3번까지 보낼 수 있습니다. |

문구 안의 숫자(100, 3)는 설정값에서 만든다.

## 파일 지도

0단계가 만드는 파일과 맡는 일이다. 괄호의 숫자는 만드는 작업이다.

```text
pyproject.toml, uv.lock, .python-version, manage.py, .importlinter, .env.example   (1)
compose.yaml          db만 (1), 전체 (14)
Makefile              db, migrate 추가 (1)
config/__init__.py    Celery 앱을 불러온다 (1)
config/settings.py    설정과 환경변수 읽기 (1), 인증·DRF 설정 (2, 3), 프록시 설정 (14)
config/urls.py        빈 주소 (1), 로그인 (3), 전체 (12)
config/celery.py      Celery 앱 (1), 스케줄 (12)
config/wsgi.py        (1)
<앱 아홉 개>/__init__.py, apps.py   (1)
common/errors.py, common/api.py, common/middleware.py   (2)
accounts/models.py, forms.py, access.py, urls.py, migrations/   (3)
courses/models.py, migrations/   (4)
applications/models.py, migrations/   (5)
applications/services.py   (6, 7, 8, 10)
applications/selectors.py  (9)
exports/models.py, migrations/   (11)
자리 파일              (12) 아래 12번의 표
Dockerfile, docker/, templates/base.html, static/shared/   (14)
.github/workflows/ci.yml   (15)
tests/conftest.py, tests/factories.py   (1부터 자라난다)
tests/config/      test_settings.py (1), test_urls.py, test_schedule.py (12)
tests/common/      test_error_responses.py, test_healthz.py, urls.py (2)
tests/accounts/    test_user_model.py, test_login.py, test_access.py, urls.py (3)
tests/models/      test_course_model.py (4), test_application_model.py, test_contact_notice_model.py (5), test_export_job_model.py (11)
tests/applications/ test_create_application.py (6), test_update_application.py, test_notice_sync.py (7), test_delete_application.py (8), test_selectors.py, test_notice_state.py, test_due_notices.py (9), test_manual_notice.py (10)
tests/harness/     conftest.py, test_layers.py, test_application_access.py, test_service_purity.py, test_ownership.py, test_hooks.py, test_check_harness.py, test_log_privacy.py (13)
```

---

## 작업 1. 프로젝트 뼈대

**만드는 파일**: `pyproject.toml`, `uv.lock`, `.python-version`(3.13), `manage.py`, `config/{__init__,settings,urls,celery,wsgi}.py`, 앱 아홉 개(`common`, `accounts`, `courses`, `notifications`, `applications`, `exports`, `portal`, `backoffice`, `demo`)의 `__init__.py`와 `apps.py`, `.importlinter`, `.env.example`, `compose.yaml`(db만), `tests/__init__.py`, `tests/conftest.py`, `tests/factories.py`, `tests/config/__init__.py`, `tests/config/test_settings.py`
**고치는 파일**: `Makefile`, `.gitignore`(필요하면)

**정하는 것**

- 의존성: `django>=5.2,<5.3`, `djangorestframework`, `drf-spectacular`, `psycopg[binary]`, `celery`, `redis`, `gunicorn`, `gspread`, `google-auth`, `pillow`. 개발용 묶음: `pytest`, `pytest-django`, `time-machine`, `ruff`, `import-linter`. `requires-python = ">=3.13,<3.14"`. django-celery-results와 django-health-check는 넣지 않는다(통합 단계).
- ruff: `line-length = 100`, `target-version = "py313"`, `select = ["E", "F", "W", "I", "B", "UP", "DJ"]`, `ignore = ["E501"]`, 마이그레이션 폴더는 제외. 기존 `scripts/`가 이 설정으로 통과한다(확인함).
- pytest: `DJANGO_SETTINGS_MODULE = "config.settings"`, `testpaths = ["tests"]`, `pythonpath = ["."]`. 테스트 폴더는 패키지다(`from tests.factories import ...`).
- `.importlinter`: `root_packages`에 앱 아홉 개, 계약 하나(`type = layers`).

```ini
layers =
    demo
    portal | backoffice
    exports
    applications
    courses | notifications
    accounts
    common
```

- `config/settings.py`의 환경변수 읽기 함수(같은 파일에 둔다):

```python
def env_str(name: str, default: str = "") -> str
def env_int(name: str, default: int) -> int
def env_bool(name: str, default: bool = False) -> bool      # "1", "true", "yes"가 참
def env_list(name: str, default: str = "") -> list[str]     # 쉼표로 나누고 빈 값은 버린다
def database_name_for_tests(base_dir: pathlib.Path) -> str   # "test_" + 폴더 이름의 영숫자 밖을 "_"로, 소문자, 63자까지
```

- 설정값:

| 설정 | 값 |
|---|---|
| `TIME_ZONE`, `USE_TZ`, `LANGUAGE_CODE` | `"Asia/Seoul"`, `True`, `"ko-kr"` |
| `INSTALLED_APPS` | `django.contrib.{auth,contenttypes,sessions,staticfiles}`, `rest_framework`, `drf_spectacular`, 앱 아홉 개. `django.contrib.admin`은 없다 |
| `ALLOWED_HOSTS` | `env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")` |
| `SECRET_KEY`, `DEBUG` | `DJANGO_SECRET_KEY`(기본값은 개발 전용 문자열), `DJANGO_DEBUG`(기본 거짓) |
| `DATABASES` | `POSTGRES_DB`·`POSTGRES_USER`·`POSTGRES_PASSWORD`(기본 `awesomeschool`), `POSTGRES_HOST`(기본 `localhost`), `POSTGRES_PORT`(기본 5432), `TEST.NAME = database_name_for_tests(BASE_DIR)` |
| 메일 | `EMAIL_HOST`(기본 `localhost`), `EMAIL_PORT`(기본 1025), `EMAIL_TIMEOUT = 10`, `DEFAULT_FROM_EMAIL` |
| Celery | `CELERY_BROKER_URL = env_str("REDIS_URL", "redis://localhost:6379/0")`, `CELERY_TIMEZONE = "Asia/Seoul"`, `CELERY_TASK_IGNORE_RESULT = True`, `CELERY_TASK_PUBLISH_RETRY = False`, `CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 3, "socket_timeout": 3}` |
| 업무 설정 | `CONTACT_NOTICE_SEND_HOUR=8`, `CONTACT_NOTICE_MAX_ATTEMPTS=3`, `MANUAL_NOTICE_DAILY_LIMIT=3`, `MANUAL_NOTICE_BULK_LIMIT=100`, `SHEETS_EXPORT_MAX_ROWS=5000`, `EXPORT_STALE_MINUTES=10`, `APPLICATION_THROTTLE_RATE="300/hour"`, `GOOGLE_SHEETS_SPREADSHEET_ID`(환경변수, 기본 빈 값), `GOOGLE_SERVICE_ACCOUNT_FILE`(환경변수, 기본 빈 값) |
| 파일 | `STATIC_URL="/static/"`, `STATIC_ROOT=BASE_DIR/"staticfiles"`, `STATICFILES_DIRS=[BASE_DIR/"static"]`, `MEDIA_URL="/media/"`, `MEDIA_ROOT=BASE_DIR/"media"`, `TEMPLATES`의 `DIRS=[BASE_DIR/"templates"]` |
| `LOGGING` | 콘솔 하나, `INFO` |

- `config/celery.py`: `app = Celery("config")`, `config_from_object("django.conf:settings", namespace="CELERY")`, `autodiscover_tasks()`. 스케줄은 12번에서 넣는다.
- `tests/conftest.py`의 공용 픽스처:

```python
@pytest.fixture(autouse=True)
def queued_tasks(monkeypatch) -> list[tuple[str, tuple, dict]]:
    """celery.app.task.Task.apply_async를 가로채 (작업 이름, args, kwargs)를 모은다. Redis에 닿지 않는다."""


@pytest.fixture
def run_concurrently() -> Callable[..., list]:
    """함수들을 스레드마다 하나씩 동시에 시작해(Barrier) 결과나 예외를 순서대로 돌려준다.
    스레드는 끝날 때 자기 DB 연결을 닫는다. django_db(transaction=True)인 테스트에서 쓴다."""
```

- `tests/factories.py`는 평범한 함수로 만든다(라이브러리를 쓰지 않는다). 모델이 생기는 작업에서 함수를 더한다. 신청과 안내 기록은 서비스를 거치지 않고 직접 만든다(오늘이나 과거의 날짜가 필요하다).
- `Makefile`: `db`(`docker compose up -d --wait db`), `migrate`(`uv run python manage.py migrate`)를 더한다.
- `compose.yaml`: `db`(postgres:17, `pg_isready` 상태 확인, 이름 있는 볼륨, 포트 `"${POSTGRES_PORT:-5432}:5432"`).
- `.env.example`: 위 표의 환경변수 전부와 `CSRF_TRUSTED_ORIGINS`. 값은 로컬 기본값이고 비밀값은 비운다.

**테스트** `tests/config/test_settings.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_time_zone_is_seoul` | `TIME_ZONE == "Asia/Seoul"`, `USE_TZ is True`, `CELERY_TIMEZONE == "Asia/Seoul"` |
| `test_business_settings_have_documented_values` | 위 "업무 설정"의 일곱 값 |
| `test_env_list_splits_and_drops_blanks` | `"a.com, b.com,,"` → `["a.com", "b.com"]` |
| `test_env_bool_and_env_int_parse_values` | `"1"`, `"true"` 참. `"0"`, 빈 값 거짓. 숫자가 아니면 `ImproperlyConfigured` |
| `test_database_name_follows_folder_name` | `Path("/x/awesomeschool_submission-track-a")` → `"test_awesomeschool_submission_track_a"`. 63자를 넘지 않는다 |
| `test_installed_apps_are_nine_apps_without_admin` | 앱 아홉 개가 있고 `django.contrib.admin`이 없다 |
| `test_queue_publish_is_intercepted` | 임시 작업의 `.delay(1)`이 `queued_tasks`에 한 건으로 남는다 |

**확인**

- [ ] `uv sync` 뒤 `uv.lock`이 생긴다
- [ ] `make db` 뒤 `make test TEST_ARGS=tests/config`가 통과한다
- [ ] `make check` 통과(`lint`, `harness-check`, 마이그레이션 검사, `lint-imports`, 전체 테스트)
- [ ] 커밋 `chore: 프로젝트 뼈대와 설정을 만든다`

## 작업 2. 공통

**만드는 파일**: `common/errors.py`, `common/api.py`, `common/middleware.py`, `tests/common/{__init__,urls,test_error_responses,test_healthz}.py`
**고치는 파일**: `config/settings.py`(`MIDDLEWARE`의 맨 앞에 `HealthCheckMiddleware`, `REST_FRAMEWORK`)

**함수의 모양**

```python
# common/errors.py
NON_FIELD = "non_field_errors"

class ServiceError(Exception): ...

class ValidationFailed(ServiceError):
    def __init__(self, errors: dict[str, list[str]]) -> None    # self.errors

class Conflict(ServiceError):
    def __init__(self, code: str, message: str, extra: dict | None = None) -> None   # self.code, self.message, self.extra

# common/api.py
def exception_handler(exc: Exception, context: dict) -> Response | None

# common/middleware.py
class HealthCheckMiddleware:      # GET, HEAD /healthz → 200 "ok"(text/plain). request.get_host()를 부르지 않는다
```

- `REST_FRAMEWORK`: `EXCEPTION_HANDLER = "common.api.exception_handler"`, `DEFAULT_AUTHENTICATION_CLASSES = [SessionAuthentication]`, `DEFAULT_SCHEMA_CLASS = "drf_spectacular.openapi.AutoSchema"`, `DEFAULT_THROTTLE_RATES = {"application_create": APPLICATION_THROTTLE_RATE}`. 기본 권한 클래스는 3번에서 넣는다.
- 응답의 모양(D2):

| 예외 | 코드 | 본문 |
|---|---|---|
| `ValidationFailed` | 400 | `{"errors": exc.errors}` |
| DRF `ValidationError`(본문이 dict) | 400 | `{"errors": <DRF의 detail>}` |
| DRF `ValidationError`(본문이 list) | 400 | `{"errors": {"non_field_errors": [...]}}` |
| `Conflict` | 409 | `{"code": exc.code, "message": exc.message, **exc.extra}` |
| `ObjectDoesNotExist`, `Http404`, DRF `NotFound` | 404 | `{"code": "not_found", "message": "요청한 데이터를 찾을 수 없습니다."}` |
| DRF `NotAuthenticated`, `PermissionDenied` | 403 | `{"code": "forbidden", "message": "로그인한 담당자만 쓸 수 있습니다."}` |
| DRF `Throttled` | 429 | `{"code": "throttled", "message": "요청이 너무 많습니다. 잠시 뒤 다시 시도해 주세요."}` |
| 그 밖의 DRF `APIException` | 그 예외의 코드 | `{"code": exc.default_code, "message": str(exc.detail)}` |
| 그 밖 | `None`을 돌려준다(500) | |

**테스트**

`tests/common/urls.py`에 예외를 던지기만 하는 테스트용 뷰를 두고 `@pytest.mark.urls("tests.common.urls")`로 부른다.

`tests/common/test_error_responses.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_validation_failed_becomes_400_with_field_errors` | 400, `{"errors": {"email": ["x"]}}` |
| `test_serializer_error_has_same_shape_as_validation_failed` | DRF 시리얼라이저의 오류도 `{"errors": {...}}` |
| `test_list_validation_error_goes_under_non_field_errors` | `ValidationError(["x"])` → `{"errors": {"non_field_errors": ["x"]}}` |
| `test_conflict_becomes_409_with_code_message_and_extra` | `Conflict("export_in_progress", "m", {"job_id": 7})` → 409, 세 키가 모두 있다 |
| `test_model_does_not_exist_becomes_404` | `ObjectDoesNotExist` → 404, `code == "not_found"` |
| `test_anonymous_request_to_protected_view_is_403` | 403, `code == "forbidden"` |
| `test_throttled_becomes_429` | 429, `code == "throttled"` |
| `test_unknown_exception_is_not_swallowed` | `exception_handler(RuntimeError(), {})`가 `None` |

`tests/common/test_healthz.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_healthz_returns_200` | `GET /healthz` → 200, 본문 `ok` |
| `test_healthz_answers_for_any_host` | `HTTP_HOST="unknown.example"`이어도 200 |
| `test_other_paths_still_reject_unknown_host` | 같은 호스트로 다른 주소를 부르면 400 |
| `test_healthz_does_not_query_database` | 쿼리 0건 |

**확인**

- [ ] `make test TEST_ARGS=tests/common`, `make check`
- [ ] 커밋 `feat: 서비스 예외와 공통 오류 응답, 상태 확인을 만든다`

## 작업 3. 계정

**규칙**: AUTH-01, AUTH-02(spec 3절)
**만드는 파일**: `accounts/models.py`, `accounts/forms.py`, `accounts/access.py`, `accounts/urls.py`, `accounts/migrations/0001_initial.py`, `tests/accounts/{__init__,urls,test_user_model,test_login,test_access}.py`
**고치는 파일**: `config/settings.py`, `config/urls.py`, `tests/factories.py`, `tests/conftest.py`

**함수의 모양**

```python
# accounts/models.py
class UserManager(BaseUserManager):
    def create_user(self, email: str, password: str | None = None, *, name: str = "", **extra) -> User
    def get_by_natural_key(self, email: str) -> User     # 소문자로 바꿔 찾는다

class User(AbstractBaseUser):
    email = EmailField(unique=True)      # save()가 앞뒤 공백을 떼고 소문자로 바꾼다
    name = CharField(max_length=100, blank=True)
    is_active = BooleanField(default=True)
    created_at = DateTimeField(auto_now_add=True)
    USERNAME_FIELD = "email"; REQUIRED_FIELDS = []
    # 제약: CheckConstraint(email == Lower(email), name="accounts_user_email_lowercase")

# accounts/forms.py
LOGIN_ERROR = "이메일 또는 비밀번호가 올바르지 않습니다"
class EmailAuthenticationForm(AuthenticationForm)   # 입력한 이메일을 소문자로 바꾼다. invalid_login과 inactive가 같은 문구다

# accounts/access.py
class StaffRequiredMixin(LoginRequiredMixin)        # 화면용. 로그인하지 않았으면 로그인 화면으로 보낸다
class IsStaff(BasePermission)                       # API용. is_authenticated and is_active

# accounts/urls.py   (config/urls.py가 "manage/" 아래에 건다)
path("login/",  LoginView(authentication_form=EmailAuthenticationForm, template_name="registration/login.html", redirect_authenticated_user=True), name="login")
path("logout/", LogoutView, name="logout")          # POST만 받는다
```

- 설정: `AUTH_USER_MODEL = "accounts.User"`, `LOGIN_URL = "/manage/login/"`, `LOGIN_REDIRECT_URL = "/manage/"`, `LOGOUT_REDIRECT_URL = "/manage/login/"`, `REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"] = ["accounts.access.IsStaff"]`. 공개 API는 뷰가 `AllowAny`를 명시한다.
- 로그인 화면의 템플릿(`templates/registration/login.html`)은 B가 만든다. 그래서 실패 문구는 폼에서 확인하고, 뷰는 리다이렉트만 확인한다.
- 로그인한 뒤 비활성화된 계정은 Django의 `ModelBackend.get_user`가 걸러 익명 사용자가 된다. 따로 만들지 않고 테스트로 고정한다.
- `tests/factories.py`: `make_user(email="staff@example.com", password="test-password", name="담당자", is_active=True) -> User`. `tests/conftest.py`: `staff` 픽스처(활성 담당자), `staff_client` 픽스처(로그인한 테스트 클라이언트).

**테스트**

`tests/accounts/test_user_model.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_email_is_saved_lowercase` | `create_user("Staff@Example.COM")`의 `email == "staff@example.com"` |
| `test_email_is_unique_regardless_of_case` | 대소문자만 다른 두 번째 계정은 `IntegrityError` |
| `test_uppercase_email_written_past_save_is_rejected_by_database` | `User.objects.filter(...).update(email="A@B.C")`가 `IntegrityError` |
| `test_user_has_no_staff_or_superuser_flags` | `is_staff`, `is_superuser` 속성이 없다 |

`tests/accounts/test_login.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_auth02_wrong_email_wrong_password_and_inactive_get_same_message` | 세 경우의 폼 오류가 모두 `[LOGIN_ERROR]`로 같다 |
| `test_login_accepts_email_in_any_case` | 대문자로 입력해도 폼이 유효하다 |
| `test_login_view_redirects_to_manage_on_success` | `POST /manage/login/` → 302 `/manage/` |
| `test_logout_requires_post_and_redirects_to_login` | `GET` → 405, `POST` → 302 `/manage/login/`, 그 뒤 세션에 사용자가 없다 |

`tests/accounts/test_access.py` (`tests/accounts/urls.py`에 `StaffRequiredMixin`을 쓴 화면 하나, `IsStaff`를 쓴 API 하나, 권한을 적지 않은 API 하나)

| 이름 | 확인하는 것 |
|---|---|
| `test_auth01_anonymous_page_request_redirects_to_login` | 302, `/manage/login/?next=...` |
| `test_auth01_anonymous_api_request_is_403` | 403, `code == "forbidden"` |
| `test_auth01_staff_can_use_page_and_api` | 둘 다 200 |
| `test_auth01_user_deactivated_after_login_is_rejected` | 로그인한 뒤 `is_active=False`로 바꾸면 화면은 302, API는 403 |
| `test_auth01_api_without_explicit_permission_defaults_to_staff_only` | 권한을 적지 않은 API도 익명에게 403 |

**확인**

- [ ] `make test TEST_ARGS=tests/accounts`, `make check`
- [ ] 커밋 `feat: 담당자 계정과 로그인, 접근 검사를 만든다`

## 작업 4. 교육 모델

**규칙**: APP-03의 모델 부분(spec 4절)
**만드는 파일**: `courses/models.py`, `courses/migrations/0001_initial.py`, `tests/models/{__init__,test_course_model}.py`
**고치는 파일**: `tests/factories.py`

```python
class CourseQuerySet(QuerySet):
    def published(self) -> CourseQuerySet            # is_published=True

class Course(Model):
    title = CharField(max_length=200)
    slug = SlugField(unique=True)
    summary = CharField(max_length=200)              # 한 줄 소개
    description = TextField()
    image = ImageField(upload_to="courses/", blank=True)
    is_published = BooleanField(default=False)
    application_deadline = DateField(null=True, blank=True)
    created_at = DateTimeField(auto_now_add=True)
    objects = CourseQuerySet.as_manager()

    def is_open_on(self, day: date) -> bool          # 마감일이 없거나 day <= 마감일. 공개 여부는 보지 않는다(D8)

class CurriculumItem(Model):
    course = ForeignKey(Course, CASCADE, related_name="curriculum_items")
    order = PositiveSmallIntegerField()
    title = CharField(max_length=200)
    description = TextField(blank=True)
    # Meta: ordering = ["order"], UniqueConstraint(course, order, name="courses_curriculumitem_unique_order")
```

- `tests/factories.py`: `make_course(slug=None, title="교육", is_published=True, application_deadline=None, **fields) -> Course`. 슬러그를 주지 않으면 번호를 붙여 겹치지 않게 만든다.

**테스트** `tests/models/test_course_model.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_app03_course_is_open_through_deadline_day_and_closed_after` | 마감일이 3월 10일이면 `is_open_on(3/10)` 참, `is_open_on(3/11)` 거짓 |
| `test_app03_course_without_deadline_is_always_open` | 마감일이 없으면 참 |
| `test_published_returns_only_published_courses` | `Course.objects.published()` |
| `test_slug_is_unique` | 같은 슬러그는 `IntegrityError` |
| `test_curriculum_order_is_unique_per_course` | 같은 교육의 같은 순서는 `IntegrityError`, 다른 교육은 된다 |
| `test_curriculum_items_are_ordered_and_deleted_with_course` | 순서대로 나오고, 교육을 지우면 함께 지워진다 |

**확인**

- [ ] `make test TEST_ARGS=tests/models`, `make check`
- [ ] 커밋 `feat: 교육과 커리큘럼 모델을 만든다`

## 작업 5. 신청 모델

**규칙**: APP-01과 MAIL-01의 DB 제약(spec 5절, 8절)
**만드는 파일**: `applications/models.py`, `applications/migrations/0001_initial.py`, `tests/models/test_application_model.py`, `tests/models/test_contact_notice_model.py`
**고치는 파일**: `tests/factories.py`

```python
class Application(Model):
    class Status(TextChoices): RECEIVED="received","접수"; REVIEWING="reviewing","확인중"; COMPLETED="completed","완료"
    course = ForeignKey("courses.Course", PROTECT, related_name="applications")
    name = CharField(max_length=100)
    email = EmailField()
    address = CharField(max_length=255)
    contact_date = DateField()
    status = CharField(max_length=20, choices=Status, default=Status.RECEIVED)
    consented_at = DateTimeField()
    created_at = DateTimeField(auto_now_add=True)
    updated_at = DateTimeField(auto_now=True)
    # 제약: UniqueConstraint(course, email, name="applications_application_unique_course_email")
    #       CheckConstraint(email == Lower(email), name="applications_application_email_lowercase")
    # 인덱스: contact_date, created_at

class ApplicationStatusLog(Model):
    application = ForeignKey(Application, CASCADE, related_name="status_logs")
    from_status, to_status = CharField(max_length=20, choices=Application.Status)
    changed_by = ForeignKey(settings.AUTH_USER_MODEL, PROTECT, related_name="+")
    note = CharField(max_length=500, blank=True)
    created_at = DateTimeField(auto_now_add=True)
    # Meta: ordering = ["id"]

ADDRESS_ERROR_KINDS = frozenset({"SMTPRecipientsRefused"})
FAILURE_TONE_LABELS = {"address": "주소 확인", "error": "발송 오류"}
def failure_tone_of(error_kind: str) -> str          # "address" 또는 "error"

class ContactNotice(Model):
    class Kind(TextChoices): AUTO="auto","자동"; MANUAL="manual","수동"
    class Status(TextChoices): PENDING="pending","대기"; SENT="sent","발송 완료"; FAILED="failed","실패"; CANCELED="canceled","취소"
    application = ForeignKey(Application, CASCADE, related_name="contact_notices")
    target_date = DateField()                        # 기준 날짜. 수동은 요청한 때의 연락 가능 날짜
    kind = CharField(max_length=10, choices=Kind)
    requested_by = ForeignKey(settings.AUTH_USER_MODEL, PROTECT, null=True, blank=True, related_name="+")
    status = CharField(max_length=10, choices=Status, default=Status.PENDING)
    attempts = PositiveSmallIntegerField(default=0)
    created_at = DateTimeField(auto_now_add=True)
    last_attempted_at = DateTimeField(null=True, blank=True)
    sent_at = DateTimeField(null=True, blank=True)
    error_kind = CharField(max_length=100, blank=True)   # 예외의 이름만
    # 제약: UniqueConstraint(application, target_date, condition=Q(kind="auto"), name="applications_contactnotice_unique_auto_per_date")
    #       UniqueConstraint(application, condition=Q(kind="manual", status="pending"), name="applications_contactnotice_one_pending_manual")
    #       CheckConstraint((kind=manual & requested_by 있음) | (kind=auto & requested_by 없음), name="applications_contactnotice_requester_matches_kind")
    # 인덱스: Index(target_date, condition=Q(status="pending"), name="applications_notice_pending_idx")

    def max_attempts(self) -> int                    # 자동은 settings.CONTACT_NOTICE_MAX_ATTEMPTS, 수동은 1
    def record_success(self, now: datetime | None = None) -> None
        # attempts += 1, status = SENT, sent_at = last_attempted_at = now, error_kind = "". update_fields로 저장
    def record_failure(self, error_kind: str, now: datetime | None = None) -> None
        # attempts += 1, last_attempted_at = now, error_kind 저장. attempts >= max_attempts()이면 FAILED, 아니면 PENDING 그대로
    def failure_tone(self) -> str | None             # FAILED가 아니면 None, 맞으면 failure_tone_of(self.error_kind)
```

- 받는 주소와 본문의 필드를 두지 않는다. 신청에 삭제 표시 필드를 두지 않는다.
- `tests/factories.py`:
  - `make_application(course=None, email=None, name="신청자", address="서울시", contact_date=None, status="received", **fields) -> Application`. 이메일을 주지 않으면 번호를 붙이고, 날짜를 주지 않으면 내일이다. 안내 기록은 만들지 않는다.
  - `make_notice(application, kind="auto", status="pending", target_date=None, requested_by=None, **fields) -> ContactNotice`. 날짜를 주지 않으면 신청의 연락 가능 날짜다.

**테스트**

`tests/models/test_application_model.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_app01_same_course_and_email_violates_unique_constraint` | `IntegrityError` |
| `test_app01_same_email_on_another_course_is_allowed` | 저장된다 |
| `test_uppercase_application_email_is_rejected_by_database` | `IntegrityError` |
| `test_course_with_applications_cannot_be_deleted` | `ProtectedError` |
| `test_deleting_application_removes_status_logs_and_notices` | 행 수가 0 |
| `test_staff_referenced_by_status_log_cannot_be_deleted` | `ProtectedError` |
| `test_application_has_no_soft_delete_field` | 필드 이름에 `deleted`, `is_deleted`가 없다 |

`tests/models/test_contact_notice_model.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_mail01_auto_notice_is_unique_per_application_and_date` | 같은 (신청, 날짜)의 자동 기록 둘은 `IntegrityError`. 취소된 기록이 있어도 마찬가지다 |
| `test_mail01_auto_notices_for_different_dates_coexist` | 저장된다 |
| `test_manual_notices_can_repeat_but_only_one_pending` | 발송 완료 수동 + 대기 수동은 된다. 대기 수동 둘은 `IntegrityError` |
| `test_manual_requires_requester_and_auto_forbids_it` | 양쪽 모두 `IntegrityError` |
| `test_auto_notice_fails_on_third_failure` | 두 번까지 `pending`, 세 번째에 `failed`, `attempts == 3` |
| `test_manual_notice_fails_on_first_failure` | 한 번에 `failed` |
| `test_record_failure_stores_only_error_kind` | `error_kind == "SMTPServerDisconnected"`, `last_attempted_at == now` |
| `test_record_success_marks_sent` | `status == "sent"`, `sent_at == now`, `attempts == 1`, `error_kind == ""` |
| `test_failure_tone_separates_address_problems` | `SMTPRecipientsRefused` → `"address"`, 그 밖 → `"error"`, 실패가 아니면 `None` |
| `test_notice_stores_no_recipient_or_body` | 필드 이름에 `email`, `to`, `body`, `subject`가 없다 |

**확인**

- [ ] `make test TEST_ARGS=tests/models`, `make check`
- [ ] 커밋 `feat: 신청, 상태 이력, 안내 기록 모델을 만든다`

## 작업 6. 접수와 예약

**규칙**: APP-01~03, MAIL-02, MAIL-03(spec 5절 "기본", 8절 "예약")
**만드는 파일**: `applications/services.py`, `tests/applications/{__init__,test_create_application}.py`

```python
def create_application(*, course_slug: str, name: str, email: str, address: str,
                       contact_date: date, consented: bool) -> Application

def _sync_contact_notice(application: Application) -> None
```

**`create_application`의 순서**(전체가 `transaction.atomic()` 하나다)

1. 이메일의 앞뒤 공백을 떼고 소문자로 바꾼다.
2. 슬러그로 공개된 교육을 찾는다. 없으면 `ValidationFailed({"course": [...]})`.
3. `course.is_open_on(오늘)`이 거짓이면 `ValidationFailed({"non_field_errors": [...]})`.
4. 나머지 검사는 모아서 한 번에 던진다: `consented`가 거짓, `contact_date <= 오늘`, 같은 (교육, 이메일)이 이미 있음.
5. 신청을 만든다(`consented_at = timezone.now()`). 저장은 안쪽 `atomic()`(세이브포인트)으로 감싸고, 고유 제약 `applications_application_unique_course_email`의 `IntegrityError`는 4번의 중복 오류와 같은 `ValidationFailed`로 바꾼다. 다른 `IntegrityError`는 그대로 올린다.
6. `_sync_contact_notice(application)`.
7. 로그: `application created id=<번호>`.

**`_sync_contact_notice`의 규칙**: 신청의 지금 값만 보고 다시 계산한다. 부르는 쪽의 트랜잭션 안에서 돈다.

```text
원하는 날짜 = 상태가 완료면 없음, 아니면 application.contact_date
1. 대기 중인 자동 기록 가운데 기준 날짜가 원하는 날짜가 아닌 것을 모두 취소한다.
2. 원하는 날짜가 없으면 끝.
3. 그 날짜의 자동 기록(상태 무관)을 찾는다.
   - 대기, 발송 완료, 실패: 그대로 둔다.
   - 없거나 취소: 원하는 날짜 > 오늘이고 그 날짜의 수동 기록(대기, 발송 완료, 실패)이 없을 때만
     없으면 새로 만들고, 취소였으면 대기로 되살린다(attempts, error_kind는 그대로).
```

수동 기록과 끝난 기록(발송 완료, 실패)은 고치지 않는다. 큐와 메일을 건드리지 않는다.

**테스트** `tests/applications/test_create_application.py` (오늘은 2026-03-10으로 고정)

| 이름 | 확인하는 것 |
|---|---|
| `test_create_stores_application_with_consent_time` | 상태 `received`, `consented_at == 지금`, 이메일은 소문자 |
| `test_app01_duplicate_email_is_rejected_case_insensitively` | `A@x.com` 뒤 `a@X.com` → `errors == {"email": [...]}`, 신청은 한 건 |
| `test_app01_same_email_on_another_course_is_accepted` | 두 건 |
| `test_app01_concurrent_duplicates_accept_only_one` | `run_concurrently`로 같은 요청 둘. 성공 하나, `ValidationFailed`(키 `email`) 하나, 신청과 예약이 각각 한 건 |
| `test_app02_contact_date_today_or_past_is_rejected` | 3/10, 3/9 → 키 `contact_date` |
| `test_app02_contact_date_tomorrow_is_accepted` | 3/11 |
| `test_app02_today_is_korean_date` | UTC 3/10 15:30(한국 3/11 00:30)에 3/11은 거절, 3/12는 접수 |
| `test_app03_missing_or_unpublished_course_is_rejected` | 둘 다 `errors == {"course": [...]}` |
| `test_app03_closed_course_is_rejected_as_non_field_error` | 마감일 3/9 → 키 `non_field_errors` |
| `test_app03_course_is_open_on_deadline_day` | 마감일 3/10 → 접수 |
| `test_missing_consent_is_rejected` | 키 `consented` |
| `test_field_errors_are_reported_together` | 동의 누락과 과거 날짜를 함께 보내면 두 키가 모두 있다 |
| `test_mail02_create_schedules_auto_notice_for_contact_date` | 자동, 대기, 기준 날짜 == 연락 가능 날짜, 요청자 없음. 한 건 |
| `test_mail02_application_and_notice_roll_back_together` | `_sync_contact_notice`가 예외를 던지게 바꾸면 신청도 남지 않는다 |
| `test_mail02_create_touches_neither_queue_nor_mail` | `queued_tasks == []`, `mail.outbox == []` |
| `test_mail03_sync_twice_gives_same_result` | 두 번 불러도 기록이 한 건이고 값이 같다 |

**확인**

- [ ] `make test TEST_ARGS=tests/applications`, `make check`
- [ ] 커밋 `feat: 신청 접수와 안내 예약을 만든다`

## 작업 7. 수정과 상태 변경

**규칙**: APP-02, APP-04, APP-05, MAIL-03(spec 5절 "수정과 상태 변경", 8절 "신청이 바뀌었을 때의 예약")
**고치는 파일**: `applications/services.py`
**만드는 파일**: `tests/applications/test_update_application.py`, `tests/applications/test_notice_sync.py`

```python
EDITABLE_FIELDS = ("name", "email", "address", "contact_date", "status")

def update_application(*, application_id: int, actor: User, changes: Mapping[str, Any],
                       note: str = "") -> Application
```

**순서**(전체가 `transaction.atomic()` 하나다)

1. `changes`에 `EDITABLE_FIELDS` 밖의 키가 있으면 `ValueError`(호출한 코드의 잘못이다. 교육은 바꿀 수 없다).
2. `select_for_update()`로 신청 행을 잠그고 읽는다. 없으면 `Application.DoesNotExist`를 그대로 올린다.
3. 항목마다 지금 값과 비교해 **바뀐 것만** 검사한다. 이메일은 소문자로 바꾼 뒤 비교한다.
   - 이메일이 바뀜: 같은 교육에 그 이메일의 다른 신청이 있으면 `ValidationFailed({"email": [...]})`.
   - 날짜가 바뀜: `새 날짜 <= 오늘`이면 `ValidationFailed({"contact_date": [...]})`.
   - 오류는 모아서 한 번에 던진다.
4. 상태가 바뀌었으면 `ApplicationStatusLog(from_status=잠근 행의 상태, to_status, changed_by=actor, note=note)`를 만든다. 상태가 같으면 이력을 만들지 않고 `note`를 버린다.
5. 바뀐 항목이 있으면 `update_fields`로 저장한다(`updated_at` 포함). `consented_at`은 건드리지 않는다. 고유 제약의 `IntegrityError`는 6번 작업과 같은 방식으로 바꾼다.
6. `_sync_contact_notice(application)`. 바뀐 것이 없어도 부른다.
7. 로그: `application updated id=<번호> by=<담당자 번호> fields=<바뀐 항목의 이름>`. 값은 쓰지 않는다.

**테스트** `tests/applications/test_update_application.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_update_changes_name_email_address` | 값이 바뀌고 이메일은 소문자 |
| `test_update_rejects_unknown_fields` | `{"course": ...}`, `{"consented_at": ...}` → `ValueError`, 값은 그대로 |
| `test_update_of_missing_application_raises_does_not_exist` | `Application.DoesNotExist` |
| `test_update_never_overwrites_consent_time` | `consented_at`이 처음 값 |
| `test_app01_update_to_email_used_by_another_application_is_rejected` | 키 `email` |
| `test_app01_update_keeping_own_email_is_allowed` | 자기 이메일을 대문자로 보내도 통과 |
| `test_app02_past_contact_date_does_not_block_other_edits` | 연락 가능 날짜가 어제인 신청의 주소와 상태를 고칠 수 있다. 같은 날짜를 함께 실어 보내도 된다 |
| `test_app02_changed_contact_date_must_be_after_today` | 오늘로 바꾸면 키 `contact_date`, 내일은 통과 |
| `test_app04_status_change_writes_log` | `from_status`, `to_status`, `changed_by`, `note`, 시각 |
| `test_app04_same_status_writes_no_log_and_is_not_rejected` | 이름과 지금 상태를 함께 보내면 이름만 바뀌고 이력은 0건 |
| `test_app04_status_can_move_in_any_direction` | 완료 → 접수 → 확인중, 이력 두 건 |
| `test_app04_status_and_log_roll_back_together` | `_sync_contact_notice`가 예외를 던지면 상태도 이력도 그대로 |
| `test_app05_concurrent_status_changes_keep_log_chain` | `run_concurrently`로 접수→확인중, 접수→완료를 동시에. 이력 두 건, `logs[0].from_status == "received"`, `logs[1].from_status == logs[0].to_status`, 신청의 상태 == `logs[1].to_status` |

`tests/applications/test_notice_sync.py` (오늘은 2026-03-10. 모든 테스트가 `update_application`을 거친다)

| 이름 | 확인하는 것 |
|---|---|
| `test_mail03_date_change_before_sending_moves_reservation` | 이전 날짜는 `canceled`, 새 날짜에 `pending` |
| `test_mail03_date_change_after_sending_keeps_sent_and_reserves_new_date` | `sent`는 그대로, 새 날짜에 `pending` |
| `test_mail03_returning_to_already_sent_date_reserves_nothing` | 대기 기록이 0건 |
| `test_mail03_returning_to_canceled_date_revives_single_row` | A→B→A. A의 자동 기록은 한 건이고 `pending`, B는 `canceled` |
| `test_mail03_contact_edits_and_reviewing_keep_reservation` | 이름, 이메일, 주소, 접수→확인중 뒤에도 같은 행이 `pending` |
| `test_mail03_completing_cancels_pending_reservation` | `canceled` |
| `test_mail03_reopening_with_future_date_revives_reservation` | 날짜가 3/11 이후면 다시 `pending` |
| `test_mail03_reopening_on_contact_date_reserves_nothing` | 날짜가 3/10(오늘)이면 `canceled` 그대로 |
| `test_mail03_same_day_edit_keeps_todays_pending_reservation` | 오늘이 기준 날짜인 대기 기록은 이름 변경 뒤에도 `pending` |
| `test_mail03_sync_leaves_manual_and_finished_records_alone` | 수동 대기, 발송 완료, 실패 기록의 값이 완료 처리와 날짜 변경 뒤에도 같다 |
| `test_mail03_date_with_manual_notice_is_not_reserved_again` | 수동 발송 완료 기록이 있는 날짜의 취소된 자동 예약은 이름 변경 뒤에도 `canceled`(D3) |

**확인**

- [ ] `make test TEST_ARGS=tests/applications`, `make check`
- [ ] 커밋 `feat: 신청 수정과 상태 변경, 이력을 만든다`

## 작업 8. 삭제

**규칙**: DATA-01(spec 5절 "삭제")
**고치는 파일**: `applications/services.py`
**만드는 파일**: `tests/applications/test_delete_application.py`

```python
def delete_application(*, application_id: int, actor: User) -> None
```

- `transaction.atomic()` 안에서 `select_for_update()`로 읽고(없으면 `DoesNotExist`) `delete()`한다. 이력과 안내 기록은 CASCADE로 지워진다.
- 로그: `application deleted id=<번호> by=<담당자 번호>`.

**테스트** `tests/applications/test_delete_application.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_data01_delete_removes_application_logs_and_notices` | 이력 한 건, 대기 예약 한 건, 발송 완료 한 건이 있는 신청을 지우면 세 표에 그 신청의 행이 없다 |
| `test_data01_deleted_application_is_missing_for_update_and_delete` | 같은 번호로 `update_application`, `delete_application` → `DoesNotExist` |
| `test_data01_same_email_can_apply_again_after_delete` | 지운 뒤 `create_application`이 성공하고 새 예약이 생긴다 |
| `test_data01_delete_leaves_other_applications_alone` | 다른 신청과 그 기록은 그대로 |
| `test_data02_delete_log_has_only_ids` | `caplog`에 신청 번호와 담당자 번호가 있고 이름, 이메일, 주소가 없다 |

지운 번호의 조회는 9번, 수동 발송은 10번의 테스트가 본다.

**확인**

- [ ] `make test TEST_ARGS=tests/applications`, `make check`
- [ ] 커밋 `feat: 신청 삭제를 만든다`

## 작업 9. 조회

**규칙**: MAIL-05, MAIL-06, DATA-01(spec 7절 "목록 조회 파라미터", 8절 "발송", "안내의 상태")
**만드는 파일**: `applications/selectors.py`, `tests/applications/test_selectors.py`, `tests/applications/test_notice_state.py`, `tests/applications/test_due_notices.py`

```python
NOTICE_STATE_LABELS = {"sent": "발송 완료", "due_today": "오늘 발송 예정", "scheduled": "예정",
                       "failed": "실패", "none": "", "missed": "미발송"}
MAIL_FILTERS = ("missed", "failed")
ORDERING_CHOICES = ("-created_at", "created_at", "contact_date", "-contact_date")   # 기본은 "-created_at"

def with_notice_state(queryset: QuerySet[Application], today: date | None = None) -> QuerySet[Application]
    # 주석 둘을 붙인다. notice_state_value: 위 여섯 값 중 하나
    #                  notice_error_kind: 지금 날짜의 가장 최근 실패 기록의 error_kind(없으면 "")

def list_applications(filters: Mapping[str, Any] | None = None, *, today: date | None = None) -> QuerySet[Application]

def get_application(application_id: int) -> Application      # select_related("course"), 주석 포함. 없으면 DoesNotExist

def notice_state(application: Application, today: date | None = None) -> str

def contact_notices_due_for_sending(*, now: datetime | None = None) -> QuerySet[ContactNotice]
```

**안내의 상태**(`with_notice_state`의 `Case`. 위에서부터 먼저 맞는 것). "기록"은 그 신청의 안내 기록 가운데 기준 날짜가 신청의 지금 연락 가능 날짜이고 취소가 아닌 것이다. 각 줄은 `Exists` 하위 쿼리다.

| 순서 | 값 | 조건 |
|---|---|---|
| 1 | `sent` | 발송 완료 기록이 있다 |
| 2 | `due_today` | 대기 중인 수동 기록이 있다. 또는 대기 중인 자동 기록이 있고 연락 가능 날짜 == 오늘 |
| 3 | `scheduled` | 대기 중인 자동 기록이 있고 연락 가능 날짜 > 오늘 |
| 4 | `failed` | 실패 기록이 있다 |
| 5 | `none` | 신청의 상태가 완료다. 또는 연락 가능 날짜 > 오늘 |
| 6 | `missed` | 그 밖 |

- `notice_state(application, today)`: `today`가 없고 신청에 `notice_state_value` 주석이 있으면 그 값을 돌려준다. 아니면 `with_notice_state(그 신청 한 건, today)`로 한 번 조회한다. 식은 `with_notice_state` 한 곳에만 있다.
- `list_applications`의 필터. 값은 문자열이나 이미 바뀐 자료형을 모두 받는다. 빈 문자열과 `None`은 없는 것으로 본다. 모르는 키(`page` 포함)는 무시한다.

| 키 | 동작 | 잘못된 값 |
|---|---|---|
| `course` | 교육의 슬러그가 같은 것 | 없는 슬러그는 빈 결과 |
| `status` | 상태가 같은 것 | `ValidationFailed({"status": ...})` |
| `contact_date_from`, `contact_date_to` | 양 끝을 포함하는 범위. `YYYY-MM-DD` 문자열이나 `date` | `ValidationFailed({"contact_date_from": ...})` |
| `q` | 앞뒤 공백을 떼고 이름 또는 이메일에 포함(`icontains`) | |
| `mail` | `notice_state_value`가 그 값인 것 | `MAIL_FILTERS` 밖이면 `ValidationFailed({"mail": ...})` |
| `ordering` | `ORDERING_CHOICES`의 값. 같은 방향의 `id`를 둘째 기준으로 붙인다 | `ValidationFailed({"ordering": ...})` |

  결과에는 항상 `select_related("course")`와 `with_notice_state(..., today)`가 붙는다. 오류는 모아서 한 번에 던진다.

- `contact_notices_due_for_sending`: 상태가 대기이고, (수동) 또는 (자동이고 기준 날짜 == `localdate(now)`이고 `localtime(now).hour >= settings.CONTACT_NOTICE_SEND_HOUR`). `id` 순서. 신청의 상태와 날짜는 여기서 보지 않는다(발송 직전의 확인이 본다, MAIL-04).

**테스트**

`tests/applications/test_notice_state.py` (오늘은 2026-03-10)

`NOTICE_CASES`라는 표 하나를 둔다. 줄마다 (이름, 신청의 상태, 연락 가능 날짜, 안내 기록들, 기대하는 값)이다.

| 줄 | 신청 | 기록 | 기대 |
|---|---|---|---|
| 자동 발송 완료 | 접수, 3/10 | 자동 `sent` 3/10 | `sent` |
| 실패 뒤 수동 발송 완료 | 접수, 3/9 | 자동 `failed` 3/9, 수동 `sent` 3/9 | `sent` |
| 수동 대기 | 완료, 3/9 | 수동 `pending` 3/9 | `due_today` |
| 오늘의 자동 대기 | 접수, 3/10 | 자동 `pending` 3/10 | `due_today` |
| 내일의 자동 대기 | 확인중, 3/11 | 자동 `pending` 3/11 | `scheduled` |
| 자동 실패 | 접수, 3/10 | 자동 `failed` 3/10 | `failed` |
| 수동 실패 | 접수, 3/9 | 자동 `canceled` 3/9, 수동 `failed` 3/9 | `failed` |
| 완료된 신청 | 완료, 3/9 | 자동 `canceled` 3/9 | `none` |
| 날짜가 오지 않음, 기록 없음 | 접수, 3/12 | 자동 `canceled` 3/12 | `none` |
| 대기 기록이 날짜를 넘김 | 접수, 3/9 | 자동 `pending` 3/9 | `missed` |
| 당일에 되돌려 예약이 없음 | 접수, 3/10 | 자동 `canceled` 3/10 | `missed` |
| 기록이 아예 없음 | 접수, 3/8 | 없음 | `missed` |
| 다른 날짜의 발송 완료만 있음 | 접수, 3/12 | 자동 `sent` 3/5, 자동 `pending` 3/12 | `scheduled` |
| 다른 날짜의 실패만 있음 | 접수, 3/9 | 자동 `failed` 3/5 | `missed` |

| 이름 | 확인하는 것 |
|---|---|
| `test_mail06_notice_state_matches_table` | 표의 줄마다 `notice_state(get_application(id)) == 기대` |
| `test_mail06_mail_filters_select_exactly_those_states` | 표 전체를 한 DB에 만들고, `mail`이 `missed`, `failed`일 때 `list_applications`의 번호 집합이 기대가 그 값인 줄의 번호 집합과 같다 |
| `test_mail06_state_is_computed_for_given_today` | "내일의 자동 대기" 줄을 `today=3/11`로 물으면 `due_today`, `today=3/12`로 물으면 `missed` |
| `test_mail06_failure_kind_is_annotated_for_failed_rows` | 실패 줄의 `notice_error_kind`가 그 기록의 `error_kind`이고 `failure_tone_of`가 `address`/`error`로 나눈다 |
| `test_mail06_labels_cover_all_states` | `NOTICE_STATE_LABELS`의 키가 여섯 값이고 문구가 spec 8절과 같다 |
| `test_mail06_list_reads_states_in_one_query` | 다섯 건의 목록에서 `notice_state`를 모두 불러도 쿼리는 한 건 |

`tests/applications/test_due_notices.py` (자동 대기 3/10, 자동 대기 3/9, 자동 대기 3/11, 수동 대기, 발송 완료, 실패, 취소 기록을 하나씩 둔다)

| 이름 | 확인하는 것 |
|---|---|
| `test_mail05_auto_notice_is_not_due_before_8` | 3/10 07:59:59 → 수동 대기만 |
| `test_mail05_auto_notice_is_due_from_8` | 3/10 08:00:00 → 수동 대기와 3/10의 자동 대기 |
| `test_mail05_past_and_future_auto_notices_are_never_due` | 3/10 23:59 → 3/9와 3/11의 자동 대기는 없다 |
| `test_mail05_manual_notice_is_due_at_any_time` | 3/10 03:00 → 수동 대기가 있다 |
| `test_mail05_finished_and_canceled_notices_are_not_due` | 발송 완료, 실패, 취소는 어느 시각에도 없다 |
| `test_mail05_send_hour_is_korean_time` | UTC 3/9 23:00(한국 3/10 08:00)에 3/10의 자동 대기가 있다 |
| `test_mail05_past_pending_notice_keeps_its_status` | 조회한 뒤에도 3/9의 기록이 `pending`이다(조회가 상태를 바꾸지 않는다) |

`tests/applications/test_selectors.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_list_without_filters_returns_all_newest_first` | 기본 정렬 `-created_at`, `-id` |
| `test_list_filters_by_course_and_status` | 각각, 그리고 함께 |
| `test_list_contact_date_range_includes_both_ends` | 3/10~3/12에 3/10과 3/12가 든다. 문자열과 `date` 모두 |
| `test_list_search_matches_name_or_email_case_insensitively` | 이름의 일부, 이메일의 일부 |
| `test_list_ordering_breaks_ties_by_id` | 연락 가능 날짜가 같은 세 건의 순서가 `contact_date`에서는 번호의 오름차순, `-contact_date`에서는 내림차순 |
| `test_list_rejects_unknown_ordering_mail_and_status` | 각각 `ordering`, `mail`, `status` 키의 `ValidationFailed`. `ordering="name"`, `mail="sent"`도 거절 |
| `test_list_rejects_malformed_dates` | `"2026-13-40"` → 키 `contact_date_from` |
| `test_list_ignores_blank_and_unknown_keys` | `{"q": "", "page": "3", "x": "y"}` → 전체 |
| `test_list_joins_course_without_extra_queries` | 목록의 `application.course.title`을 읽어도 쿼리는 한 건 |
| `test_get_application_returns_annotated_row` | `notice_state_value`가 있다 |
| `test_data01_get_application_of_deleted_id_raises_does_not_exist` | `delete_application` 뒤 `Application.DoesNotExist` |

**확인**

- [ ] `make test TEST_ARGS=tests/applications`, `make check`
- [ ] 커밋 `feat: 신청 조회와 안내의 상태, 보낼 기록의 조회를 만든다`

## 작업 10. 수동 발송 요청

**규칙**: MAIL-07, DATA-01, DATA-02(spec 8절 "수동 발송", "여러 건 수동 발송")
**고치는 파일**: `applications/services.py`
**만드는 파일**: `tests/applications/test_manual_notice.py`

```python
def request_manual_notice(*, application_id: int, actor: User, confirm_resend: bool = False) -> ContactNotice

@dataclass(frozen=True)
class ManualNoticesResult:
    requested: int
    skipped: int

def request_manual_notices(*, application_ids: Sequence[int], actor: User) -> ManualNoticesResult
```

**`request_manual_notice`의 순서**(`transaction.atomic()` 하나)

1. `select_for_update()`로 신청을 잠근다. 없으면 `DoesNotExist`.
2. 그 신청에 대기 중인 수동 기록이 있으면 `Conflict("notice_pending", ...)`.
3. 지금의 연락 가능 날짜에 발송 완료 기록이 있고 `confirm_resend`가 거짓이면 `Conflict("notice_already_sent", ...)`.
4. 그 신청의 수동 기록 가운데 생성 시각의 한국 날짜가 오늘인 것이 `settings.MANUAL_NOTICE_DAILY_LIMIT`건 이상이면 `Conflict("notice_limit", ...)`.
5. 지금의 연락 가능 날짜에 대기 중인 자동 기록을 취소한다(D3).
6. 수동 기록을 만든다: `kind=manual`, `status=pending`, `target_date=application.contact_date`, `requested_by=actor`.
7. 로그: `manual notice requested id=<신청 번호> by=<담당자 번호>`.

신청의 상태는 바꾸지 않는다. 완료된 신청도 받는다. 큐와 메일을 건드리지 않는다.

**`request_manual_notices`의 순서**

1. 번호의 중복을 없앤다. `settings.MANUAL_NOTICE_BULK_LIMIT`건을 넘으면 `ValidationFailed({"application_ids": [...]})`. 아무것도 요청하지 않는다.
2. 번호마다 세이브포인트 하나 안에서: 신청을 잠그고, `notice_state`가 `missed`나 `failed`일 때만 `request_manual_notice`를 부른다. 없는 번호, 다른 상태, `Conflict`는 건너뛴 수에 더한다.
3. 로그: `manual notices requested by=<담당자 번호> requested=<수> skipped=<수>`.

**테스트** `tests/applications/test_manual_notice.py` (오늘은 2026-03-10)

| 이름 | 확인하는 것 |
|---|---|
| `test_mail07_request_creates_pending_manual_notice_with_requester` | 수동, 대기, 요청자 == `actor`, 기준 날짜 == 연락 가능 날짜 |
| `test_mail07_request_does_not_send_or_enqueue` | `queued_tasks == []`, `mail.outbox == []` |
| `test_mail07_request_keeps_application_status` | 상태가 그대로 |
| `test_mail07_completed_application_can_be_requested` | 완료된 신청도 기록이 생긴다 |
| `test_mail07_second_request_while_pending_is_rejected` | `Conflict`, `code == "notice_pending"`, 기록은 한 건 |
| `test_mail07_already_sent_requires_confirmation` | 확인 없이 `notice_already_sent`, `confirm_resend=True`면 생긴다 |
| `test_mail07_sent_for_previous_date_needs_no_confirmation` | 다른 날짜의 발송 완료만 있으면 확인 없이 생긴다(D4) |
| `test_mail07_daily_limit_is_three_per_application` | 같은 날 세 번(사이에 `record_failure`로 끝냄) 뒤 네 번째는 `notice_limit`. 다른 신청은 된다 |
| `test_mail07_daily_limit_resets_on_next_korean_day` | 3/11 00:00:01에는 다시 된다 |
| `test_mail07_request_cancels_pending_auto_notice_for_date` | 날짜가 내일인 신청과 오늘인 신청 모두, 자동 대기 기록이 `canceled`가 된다 |
| `test_mail07_canceled_auto_notice_stays_canceled_after_later_edit` | 요청 뒤 `update_application`으로 이름을 바꿔도 자동 기록은 `canceled` |
| `test_mail07_concurrent_requests_create_one_notice` | `run_concurrently`로 둘. 하나는 성공, 하나는 `notice_pending`, 수동 대기는 한 건 |
| `test_data01_manual_request_for_deleted_application_raises_does_not_exist` | `DoesNotExist` |
| `test_mail07_bulk_accepts_only_missed_and_failed` | 9번의 표에서 값마다 한 건씩 여섯 건과 없는 번호 하나를 보내면 `requested == 2`, `skipped == 5` |
| `test_mail07_bulk_counts_duplicate_ids_once` | 같은 번호 둘 → `requested == 1`, `skipped == 0` |
| `test_mail07_bulk_over_limit_is_rejected_whole` | 101건 → `ValidationFailed`(키 `application_ids`), 기록 0건. 100건은 된다 |
| `test_mail07_bulk_continues_after_one_rejection` | 한 건이 하루 한도에 걸려도 나머지는 요청된다 |
| `test_data02_manual_notice_logs_have_only_ids_and_counts` | `caplog`에 이름, 이메일, 주소가 없다 |

**확인**

- [ ] `make test TEST_ARGS=tests/applications`, `make check`
- [ ] 커밋 `feat: 안내의 수동 발송 요청을 만든다`

## 작업 11. 내보내기 작업 모델

**규칙**: EXPORT-03의 DB 제약(spec 10절 "동시 실행")
**만드는 파일**: `exports/models.py`, `exports/migrations/0001_initial.py`, `tests/models/test_export_job_model.py`

```python
class ExportJob(Model):
    class Status(TextChoices):
        QUEUED = "queued", "대기"
        RUNNING = "running", "실행중"
        SUCCEEDED = "succeeded", "완료"
        FAILED = "failed", "실패"

    FILTER_KEYS = ("course", "status", "contact_date_from", "contact_date_to")
    ACTIVE_STATUSES = (Status.QUEUED, Status.RUNNING)

    requested_by = ForeignKey(settings.AUTH_USER_MODEL, PROTECT, related_name="+")
    filters = JSONField(default=dict)  # FILTER_KEYS의 키만. 검색어를 저장하지 않는다
    spreadsheet_id = CharField(max_length=100)
    status = CharField(max_length=10, choices=Status, default=Status.QUEUED)
    row_count = PositiveIntegerField(null=True, blank=True)
    result_url = URLField(blank=True)
    error_kind = CharField(max_length=100, blank=True)
    created_at = DateTimeField(auto_now_add=True)
    started_at = DateTimeField(null=True, blank=True)
    finished_at = DateTimeField(null=True, blank=True)
    # 제약: UniqueConstraint(spreadsheet_id, condition=Q(status__in=ACTIVE_STATUSES), name="exports_exportjob_one_active_per_sheet")
```

- `filters`의 키는 `save()`가 본다. `FILTER_KEYS` 밖의 키가 있으면 `ValueError`를 던진다. DB 제약은 진행 중인 작업의 고유 제약 하나다.

**테스트** `tests/models/test_export_job_model.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_export03_second_active_job_for_same_sheet_is_rejected_by_database` | 대기 + 대기, 대기 + 실행중, 실행중 + 대기 모두 `IntegrityError` |
| `test_export03_finished_jobs_do_not_block_new_job` | 완료와 실패가 있어도 새 대기가 저장된다 |
| `test_export03_other_sheet_can_run_at_same_time` | 스프레드시트 ID가 다르면 저장된다 |
| `test_export_job_rejects_filter_keys_outside_allow_list` | `{"q": "kim"}` → `ValueError`, 행이 생기지 않는다 |
| `test_requester_of_export_job_cannot_be_deleted` | `ProtectedError` |

**확인**

- [ ] `make test TEST_ARGS=tests/models`, `make check`
- [ ] 커밋 `feat: 내보내기 작업 모델을 만든다`

## 작업 12. 주소와 자리

**규칙**: OPS-02(spec 7절, 9절)
**고치는 파일**: `config/urls.py`, `config/celery.py`
**만드는 파일**: 아래 표의 자리 파일, `templates/exports/_panel.html`, `tests/{portal,backoffice,notifications,exports,demo}/__init__.py`, `tests/notifications/pending_tasks.txt`, `tests/exports/pending_tasks.txt`, `tests/config/test_urls.py`, `tests/config/test_schedule.py`

**주소와 뷰 클래스**(갈래는 이름을 바꾸지 않는다)

| 주소 | 뷰 클래스 | 주소의 이름 | 파일 | 갈래 |
|---|---|---|---|---|
| `/` | `CourseListPageView` | `portal:course-list` | `portal/views.py`, `portal/urls.py` | A |
| `/courses/<slug:slug>/` | `CourseDetailPageView` | `portal:course-detail` | 같음 | A |
| `/manage/` | `ApplicationListPageView` | `backoffice:application-list` | `backoffice/views.py`, `backoffice/urls.py` | B |
| `/manage/applications/<int:pk>/` | `ApplicationDetailPageView` | `backoffice:application-detail` | 같음 | B |
| `/manage/login/`, `/manage/logout/` | Django의 인증 뷰 | `login`, `logout` | `accounts/urls.py`(3번) | 0단계 |
| `/api/v1/courses/` | `CourseListAPIView` | `api-course-list` | `courses/api.py`, `courses/api_urls.py` | A |
| `/api/v1/courses/<slug:slug>/` | `CourseDetailAPIView` | `api-course-detail` | 같음 | A |
| `/api/v1/applications/` | `ApplicationCreateAPIView` | `api-application-create` | `applications/api/public.py`, `public_urls.py` | A |
| `/api/v1/manage/applications/` | `ApplicationListAPIView` | `api-manage-application-list` | `applications/api/manage.py`, `manage_urls.py` | B |
| `/api/v1/manage/applications/<int:pk>/` | `ApplicationDetailAPIView` | `api-manage-application-detail` | 같음 | B |
| `/api/v1/manage/applications/<int:pk>/notice/` | `ApplicationNoticeAPIView` | `api-manage-application-notice` | 같음 | B |
| `/api/v1/manage/applications/notices/` | `ApplicationBulkNoticeAPIView` | `api-manage-application-bulk-notice` | 같음 | B |
| `/api/v1/manage/applications/export.csv` | `ApplicationCsvExportView` | `api-manage-application-export-csv` | `exports/api.py` | D |
| `/api/v1/exports/` | `ExportJobCreateAPIView` | `api-export-create` | `exports/api.py`, `exports/urls.py` | D |
| `/api/v1/exports/<int:pk>/` | `ExportJobDetailAPIView` | `api-export-detail` | 같음 | D |
| `/api/schema/`, `/api/docs/` | `SpectacularAPIView`, `SpectacularSwaggerView` | `api-schema`, `api-docs` | `config/urls.py` | 0단계 |

- `export.csv`의 주소는 `config/urls.py`가 `manage_urls`를 불러오기 **전에** 직접 건다. 신청 앱이 위층의 `exports`를 가져오지 않게 한다.
- 자리 뷰: 화면은 `View`의 하위 클래스이고 `get`이 501을 돌려준다. API는 처리 메서드가 없는 `APIView`의 하위 클래스다(권한 통과 뒤 405). 본문은 없다.
- 빈 모듈로 만드는 자리: `applications/api/__init__.py`, `applications/api/serializers_public.py`, `applications/api/serializers_manage.py`, `courses/serializers.py`, `applications/tasks.py`, `applications/mailing.py`, `notifications/mail.py`, `exports/{services,sheets,csv,tasks,serializers}.py`. 한 줄짜리 설명만 둔다.
- `templates/exports/_panel.html`: 주석 한 줄만 있는 빈 조각. B가 `{% include "exports/_panel.html" %}`로 끼운다.

**스케줄** `config/celery.py`

```python
app.conf.beat_schedule = {
    "dispatch-contact-notices": {
        "task": "applications.dispatch_contact_notices",
        "schedule": crontab(minute="*/10"),
    },
    "fail-stale-exports": {"task": "exports.fail_stale_jobs", "schedule": crontab(minute="*/10")},
}
```

- 작업의 이름은 명시한다(`@shared_task(name=...)`). 스케줄에 없는 두 이름도 여기서 정한다: `applications.send_contact_notice`(C), `exports.run_export`(D).
- `tests/notifications/pending_tasks.txt`에 `applications.dispatch_contact_notices`, `tests/exports/pending_tasks.txt`에 `exports.fail_stale_jobs`를 한 줄씩 적는다. 갈래가 구현하면 그 줄을 지운다.

**테스트**

`tests/config/test_urls.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_each_address_resolves_to_its_view_class` | 위 표의 줄마다 `resolve(주소).func.view_class`의 이름과 모듈. 응답은 보지 않는다 |
| `test_each_address_name_reverses_to_its_address` | `reverse(이름)`이 표의 주소 |
| `test_export_csv_is_not_captured_by_manage_application_urls` | `export.csv`가 `exports.api.ApplicationCsvExportView`로 풀린다 |
| `test_no_admin_urls` | `/admin/`이 404 |

`tests/config/test_schedule.py`

| 이름 | 확인하는 것 |
|---|---|
| `test_ops02_every_scheduled_task_is_registered_or_pending` | 스케줄의 작업 이름마다 `app.tasks`에 있거나 두 `pending_tasks.txt` 중 하나에 있다 |
| `test_ops02_pending_names_are_not_registered` | `pending_tasks.txt`의 이름은 `app.tasks`에 없다(구현하고 줄을 지우지 않으면 실패) |
| `test_ops02_pending_names_are_all_scheduled` | `pending_tasks.txt`에 스케줄에 없는 이름이 없다 |
| `test_schedule_runs_both_tasks_every_ten_minutes` | 두 항목의 `crontab`이 `*/10` |

**확인**

- [ ] `make test TEST_ARGS=tests/config`, `make check`
- [ ] `uv run python manage.py spectacular --file /dev/null`이 오류 없이 끝난다
- [ ] 커밋 `feat: 주소와 갈래가 채울 자리, 정기 작업의 스케줄을 만든다`

## 작업 13. 구조 테스트

**규칙**: DATA-02, `AGENTS.md`의 "핵심 원칙", `docs/verification.md`의 "하네스 검사가 잡는 것"
**만드는 파일**: `tests/harness/{__init__,conftest,test_layers,test_application_access,test_service_purity,test_ownership,test_hooks,test_check_harness,test_log_privacy}.py`

검사마다 **지금의 저장소가 통과하는 테스트**와 **위반을 넣으면 걸리는 테스트**를 짝으로 둔다. 판정하는 함수는 테스트 파일 안에 두고 문자열이나 임시 폴더를 넣어 부른다.

`tests/harness/conftest.py`

```python
REPO_ROOT: pathlib.Path
APP_NAMES: tuple[str, ...]                # 앱 아홉 개
def read_layers() -> list[set[str]]       # .importlinter의 layers를 위에서부터 읽는다. 층의 순서는 그 파일 하나에만 있다

@pytest.fixture
def temp_repo(tmp_path) -> pathlib.Path
    """임시 git 저장소. scripts/, .githooks/, docs/verification.md를 복사하고 main에 첫 커밋을 만든다.
    작성자 정보는 환경변수로 준다(GIT_AUTHOR_NAME 등). 실제 저장소의 설정과 훅을 쓰지 않는다."""
```

| 파일 | 이름 | 확인하는 것 |
|---|---|---|
| `test_layers.py` | `test_importlinter_layers_cover_all_apps_once` | 층에 앱 아홉 개가 한 번씩 있다 |
| | `test_importlinter_contract_passes` | `lint-imports`가 0으로 끝난다 |
| | `test_foreign_keys_point_to_same_or_lower_layer` | 모든 모델의 관계 필드가 같은 앱이나 아래층을 가리킨다. 같은 층의 다른 앱은 위반 |
| | `test_foreign_key_check_detects_upward_and_sideways_edges` | 판정 함수에 (`courses`→`applications`), (`portal`→`backoffice`)를 넣으면 둘 다 위반 |
| `test_application_access.py` | `test_application_objects_is_used_only_in_services_and_selectors` | 앱 아홉 개의 `.py`를 AST로 읽어 `Application.objects`, `Application._default_manager`, `Application._base_manager`의 사용을 찾는다. 허용: `applications/models.py`, `services.py`, `selectors.py`, 마이그레이션, `demo/` |
| | `test_application_is_deleted_only_in_delete_application` | `applications/services.py`에서 `.delete(` 호출이 `delete_application` 안에만 있다. 다른 앱의 파일에는 신청 쿼리셋의 삭제가 없다 |
| | `test_access_check_detects_direct_query` | 판정 함수에 `Application.objects.filter(...)`가 든 문자열을 넣으면 줄 번호를 돌려준다 |
| `test_service_purity.py` | `test_services_and_selectors_import_no_queue_or_mail` | 두 파일의 import에 `celery`, `django.core.mail`, `smtplib`, `notifications`, `applications.tasks`, `applications.mailing`이 없다 |
| | `test_purity_check_detects_forbidden_import` | `from django.core.mail import send_mail`이 든 문자열이 걸린다 |
| `test_ownership.py` | `test_ownership_patterns_do_not_overlap` | 갈래 둘의 패턴이 같은 경로와 맞지 않는다. 패턴끼리 비교하고, `git ls-files`의 파일마다 맞는 갈래가 하나 이하인지도 본다 |
| | `test_every_placeholder_file_belongs_to_exactly_one_track` | 12번의 자리 파일마다 맞는 갈래가 정확히 하나다 |
| | `test_scope_check_rejects_shared_file` | `temp_repo`의 `track/a-portal`에서 `applications/models.py`를 고치면 1로 끝나고 그 경로를 출력한다 |
| | `test_scope_check_rejects_rename_and_delete_of_foreign_file` | 남의 파일을 자기 폴더로 옮기거나 지우면 1 |
| | `test_scope_check_accepts_owned_paths` | `portal/views.py`, `tests/portal/test_x.py`는 0 |
| | `test_scope_check_is_unrestricted_off_track_branches` | `feat/foundation`에서는 0 |
| `test_hooks.py` | `test_edit_hook_blocks_file_outside_track` | `check_edit_scope.py`에 `track/a-portal`의 `applications/models.py` 경로를 넣으면 2 |
| | `test_edit_hook_allows_owned_file_and_non_track_branch` | 0 |
| | `test_command_hook_blocks_no_verify_force_push_and_main_override` | `git commit --no-verify`, `git commit -n -m x`, `git push --force`, `git push -f`, `git push --force-with-lease`, `ALLOW_MAIN_COMMIT=1 git commit -m x` 모두 2 |
| | `test_command_hook_allows_flag_like_text_in_message` | `git commit -m "fix: -n 옵션 설명"`, `git push origin feat/foundation`은 0 |
| | `test_pre_commit_blocks_commit_on_main` | 커밋이 있는 `main`에서 훅이 0이 아니다 |
| | `test_pre_commit_allows_first_commit_on_main` | 커밋이 없는 저장소에서는 0 |
| | `test_pre_commit_blocks_env_file_and_private_key` | `.env`를 올리거나 비밀 키의 머리글이 든 줄을 올리면 0이 아니다 |
| | `test_pre_commit_blocks_file_outside_track` | `track/a-portal`에서 `docs/spec.md`를 올리면 0이 아니다 |
| `test_check_harness.py` | `test_harness_check_passes_on_this_repository` | 0 |
| | `test_harness_check_rejects_test_with_unknown_rule` | `temp_repo`에 `def test_app99_x` → 1 |
| | `test_harness_check_rejects_table_pointing_to_missing_file` | 표에 `test_nope`를 적으면 1 |
| | `test_harness_check_rejects_duplicate_rule` | 같은 식별자 두 줄 → 1 |
| `test_log_privacy.py` | `test_data02_service_logs_contain_no_personal_data` | `caplog`를 `DEBUG`로 두고 접수, 수정(이름·이메일·주소·날짜·상태), 수동 발송, 여러 건 발송, 삭제를 차례로 실행한다. 모든 기록의 `getMessage()`와 `args`에 그 신청의 이름, 이메일(바꾸기 전과 후), 주소가 없다 |
| | `test_data02_validation_errors_do_not_echo_input` | 중복 이메일과 과거 날짜의 `ValidationFailed.errors`에 입력한 이메일과 이름이 없다 |

- 비밀 키의 머리글을 테스트 파일에 그대로 적으면 이 저장소의 커밋 전 훅에 걸린다. 문자열을 둘로 나눠 이어 붙인다.
- 이 검사들이 보지 못하는 것: 관계를 거친 접근(`course.applications`), 문자열로 만든 import, 셸로 고친 파일. 그런 것은 검토에서 본다(`docs/plan.md` 7절).

**확인**

- [ ] `make test TEST_ARGS=tests/harness`, `make check`
- [ ] 커밋 `test: 구조와 하네스의 검사를 테스트로 만든다`

## 작업 14. 실행 환경

**만드는 파일**: `Dockerfile`, `.dockerignore`, `docker/nginx/default.conf`, `docker/gunicorn.conf.py`, `docker/init.sh`, `templates/base.html`, `static/shared/base.css`, `static/shared/api.js`
**고치는 파일**: `compose.yaml`, `config/settings.py`, `.env.example`

- **`Dockerfile`**: 두 단계. 빌드 단계는 `python:3.13-slim`에 uv를 넣고 `uv sync --frozen --no-dev`. 실행 단계는 `python:3.13-slim`에 가상 환경과 소스를 복사하고 사용자 `app`(UID 10001)으로 실행한다.
- **`compose.yaml`**: 아래 여덟 개. 비밀값 없이 뜬다(기본값은 `${이름:-기본값}`).

| 서비스 | 이미지와 명령 | 기다리는 것 | 포트 |
|---|---|---|---|
| `db` | `postgres:17` | | 5432 |
| `redis` | `redis:7` | | |
| `mailpit` | `axllent/mailpit` | | 8025 |
| `init` | 앱 이미지, `docker/init.sh` | `db` 정상 | |
| `web` | 앱 이미지, `gunicorn -c docker/gunicorn.conf.py config.wsgi` | `init` 성공 | |
| `worker` | 앱 이미지, `celery -A config worker --concurrency 2` | `init` 성공, `redis` 정상 | |
| `scheduler` | 앱 이미지, `celery -A config beat`(스케줄 파일은 `/tmp`) | `init` 성공, `redis` 정상 | |
| `nginx` | `nginx:1.27` | `web` 정상(`/healthz`) | 8000 |

  `web`은 `redis`를 기다리지 않는다. Redis가 없어도 접수는 된다. 볼륨: DB, 정적 파일(`init`이 쓰고 `nginx`가 읽는다), 업로드 이미지(`init`·`web`이 쓰고 `nginx`가 읽는다).
- **`docker/init.sh`**: `migrate --noinput`, `seed_demo`(명령이 있을 때만, D12), `collectstatic --noinput`. `set -eu`.
- **`docker/gunicorn.conf.py`**: `worker_class = "gthread"`, `workers = 2`, `threads = 4`, `timeout = 30`, `bind = "0.0.0.0:8000"`. 근거를 주석으로 적는다: 웹 2×4 = 8, 워커 2, 스케줄러 1, 초기화 1로 DB 연결은 많아야 12개이고 PostgreSQL의 기본 한도 100 안이다.
- **`docker/nginx/default.conf`**: `/static/`과 `/media/`를 볼륨에서 직접 준다. `client_max_body_size 1m`. 헤더 `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`. 나머지는 `web:8000`으로 넘기고 `Host`, `X-Forwarded-For`, `X-Forwarded-Proto`를 붙인다.
- **`config/settings.py`**: `REST_FRAMEWORK["NUM_PROXIES"] = env_int("NUM_PROXIES", 1)`(요청 수 제한이 Nginx의 주소가 아니라 요청자의 주소를 센다), `CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")`, `CONN_MAX_AGE = 60`.
- **`templates/base.html`**: 블록 `title`, `head`, `content`, `scripts`. `<meta name="csrf-token" content="{{ csrf_token }}">`, `static/shared/base.css`, `static/shared/api.js`.
- **`static/shared/api.js`**: 전역 `api` 하나.

```javascript
api.request(method, url, body)   // → Promise<{ok: boolean, status: number, data: object | null}>
// X-CSRFToken을 meta 태그에서 읽어 붙인다. 본문은 JSON. credentials는 same-origin.
// HTTP 오류에도 던지지 않고 {ok: false, status, data}를 돌려준다. 204는 data가 null. 네트워크 오류는 {ok: false, status: 0, data: null}.
api.fieldErrors(data)            // → {입력란: [문구]}. 400 본문의 errors. 없으면 {}
api.message(data)                // → 문구. 409 등의 message. 없으면 기본 문구
```

- **`static/shared/base.css`**: 색과 간격의 변수(강조색 하나), 기본 글꼴과 여백, 버튼과 입력란의 기본 모양. 화면별 배치는 갈래가 한다.

**실제 실행 확인**(자동 테스트가 아니다. 결과를 16번에서 `docs/verification.md`에 적는다)

- [ ] `make up` 뒤 `docker compose ps`에서 `init`이 0으로 끝났고 나머지 일곱 개가 떠 있다
- [ ] `curl -i http://localhost:8000/healthz` → 200. `curl -i -H "Host: unknown.example" http://localhost:8000/healthz` → 200
- [ ] `curl -I http://localhost:8000/static/shared/api.js` → 200이고 보안 헤더 셋이 있다
- [ ] `docker compose exec worker celery -A config inspect ping` → 응답이 온다. `docker compose logs scheduler`에 두 스케줄이 있다. 이 시점에는 작업이 구현되지 않아 워커가 "등록되지 않은 작업"을 10분마다 기록한다. C와 D가 합쳐지면 사라진다. 그대로 적는다
- [ ] `docker compose exec web id -u` → 0이 아니다
- [ ] `docker compose stop redis` 뒤 `docker compose exec web python manage.py shell`에서 교육 하나를 만들고 `create_application(...)`을 부른다 → 신청과 대기 예약이 한 건씩 생기고 오류가 없다. 확인 뒤 그 신청을 지우고 `docker compose start redis`
- [ ] `make down` 뒤 `make up`을 다시 해도 `init`이 성공한다
- [ ] `make check`
- [ ] 커밋 `feat: 컨테이너 실행 환경과 공용 템플릿, 스크립트를 만든다`

## 작업 15. CI

**만드는 파일**: `.github/workflows/ci.yml`

- 실행 시점: 풀 리퀘스트, `main`으로의 푸시.
- 작업 `check`: `ubuntu-latest`, 서비스 컨테이너 `postgres:17`(설정의 기본값과 같은 계정), `actions/checkout`(`fetch-depth: 0`, 풀 리퀘스트면 끝 커밋을 받는다), `astral-sh/setup-uv`, `uv sync --frozen`, `make check`.
- 단계 `scope`: 풀 리퀘스트의 브랜치 이름이 `track/<글자>-...`일 때만 `bash scripts/check_ownership.sh <글자> origin/<기준 브랜치>`. CI는 분리된 커밋에서 돌아 `auto`가 브랜치 이름을 읽지 못하므로 글자를 `github.head_ref`에서 뽑아 넘긴다.
- 비밀값을 쓰지 않는다. 실제 메일과 Sheets를 부르지 않는다.

**확인**

- [ ] 워크플로 파일이 YAML로 읽힌다(`uvx yamllint .github/workflows/ci.yml`)
- [ ] `main`(첫 커밋)과 `feat/foundation`을 `origin`에 올리고 `feat/foundation` → `main`의 풀 리퀘스트를 연다. 강제 푸시를 하지 않는다
- [ ] 풀 리퀘스트의 끝 커밋에서 `check` 작업이 통과한다(D13). 실패하면 원인을 고쳐 새 커밋으로 올린다. 풀 리퀘스트는 16번과 독립 검토가 끝난 뒤에 병합 커밋으로 합친다
- [ ] 커밋 `chore: CI에서 전체 검사와 담당 경로 검사를 실행한다`

## 작업 16. 문서 맞추기

**고치는 파일**: `docs/verification.md`, `docs/plan.md`, `docs/spec.md`, `AGENTS.md`, `docs/plans/0-foundation.md`

- `docs/verification.md`의 표: 0단계가 확인한 규칙의 "테스트" 칸에 파일 이름을 적는다. 갈래가 더 확인할 규칙은 파일 이름 뒤에 갈래를 남긴다(예: `test_application_model, test_create_application, C 갈래`).

| 식별자 | 0단계의 테스트 파일 |
|---|---|
| AUTH-01 | `test_access` |
| AUTH-02 | `test_login` |
| APP-01 | `test_application_model`, `test_create_application`, `test_update_application` |
| APP-02 | `test_create_application`, `test_update_application` |
| APP-03 | `test_course_model`, `test_create_application` |
| APP-04, APP-05 | `test_update_application` |
| MAIL-01 | `test_contact_notice_model` |
| MAIL-02 | `test_create_application` |
| MAIL-03 | `test_create_application`, `test_notice_sync` |
| MAIL-05 | `test_due_notices` |
| MAIL-06 | `test_notice_state` |
| MAIL-07 | `test_manual_notice` |
| DATA-01 | `test_delete_application`, `test_selectors`, `test_manual_notice` |
| DATA-02 | `test_delete_application`, `test_manual_notice`, `test_log_privacy` |
| EXPORT-03 | `test_export_job_model` |
| OPS-02 | `test_schedule` |

- `docs/verification.md`의 검증 기록: `make check`의 결과, 14번의 실제 실행 확인, 15번의 CI 결과를 줄마다 커밋과 함께 적는다.
- `docs/plan.md`: 진행 상태의 0단계, 3절 "0단계가 만드는 함수"에 D6의 이름과 바뀐 모양, 3절의 모델 표에 D10의 제약, 4절의 1번과 14번에 D1.
- `docs/spec.md`: D2, D3, D4는 구현 전에 이미 적었다. 구현하면서 규칙이 달라진 곳이 있을 때만 고친다.
- `AGENTS.md`: 명령 표에 `make db`, `make migrate`. 테스트 DB의 안내를 `make db`로 바꾼다. D7의 예외는 이미 적었다.
- 이 문서: 구현하면서 달라진 이름과 모양을 고쳐 갈래가 그대로 옮겨 적을 수 있게 한다.

**확인**

- [ ] `make harness-check`가 "아직 테스트 파일이 없는 규칙"으로 COURSE-01, APP-06, MAIL-04, EXPORT-01, EXPORT-02, EXPORT-04, EXPORT-05, OPS-01만 알린다
- [ ] `make check`
- [ ] 커밋 `docs: 0단계의 테스트와 검증 기록을 문서에 맞춘다`
- [ ] `verify-handoff`의 형식으로 보고하고, 구현하지 않은 검토자에게 브랜치 전체의 검토를 맡긴다(plan 4절의 끝나는 조건)

---

## 놓치기 쉬운 입력

기준 문서가 직접 말하지 않지만 실제로 들어올 입력이다. 줄마다 그것을 고정하는 테스트가 위에 있다.

| 입력이나 상황 | 기대하는 동작 | 테스트 |
|---|---|---|
| 대소문자와 앞뒤 공백만 다른 이메일 | 같은 이메일로 본다. 접수, 수정, 로그인 모두 | `test_app01_duplicate_email_is_rejected_case_insensitively`, `test_app01_update_keeping_own_email_is_allowed`, `test_login_accepts_email_in_any_case` |
| 한국 시간과 UTC의 날짜가 다른 시각(00:00~09:00) | "오늘"과 08시는 한국 시간이다 | `test_app02_today_is_korean_date`, `test_mail05_send_hour_is_korean_time` |
| 같은 요청이 동시에 둘 | 접수는 하나, 수동 요청은 하나, 이력은 이어진다 | `test_app01_concurrent_duplicates_accept_only_one`, `test_mail07_concurrent_requests_create_one_notice`, `test_app05_concurrent_status_changes_keep_log_chain` |
| 날짜를 바꿨다가 되돌림(A→B→A) | 고유 제약에 걸리지 않고 A의 예약 한 건이 되살아난다 | `test_mail03_returning_to_canceled_date_revives_single_row` |
| 수동으로 보낸 뒤의 다른 수정 | 취소된 자동 예약이 되살아나 두 번 나가지 않는다 | `test_mail03_date_with_manual_notice_is_not_reserved_again`, `test_mail07_canceled_auto_notice_stays_canceled_after_later_edit` |
| 목록 주소에 손으로 넣은 값(`ordering=name`, `mail=sent`, 깨진 날짜) | 500이 아니라 그 파라미터의 400 | `test_list_rejects_unknown_ordering_mail_and_status`, `test_list_rejects_malformed_dates` |
| 여러 건 발송에 같은 번호가 여러 번, 없는 번호 | 한 번만 요청하고, 없는 번호는 건너뛴 수에 든다 | `test_mail07_bulk_counts_duplicate_ids_once`, `test_mail07_bulk_accepts_only_missed_and_failed` |

**수동 요청이 대기 중일 때 연락 가능 날짜를 바꾸는 경우**: 대기 중인 수동 요청이 새 날짜로 따라가고 새 날짜에는 자동 안내를 예약하지 않는다(R14). 처음에는 이것을 표시의 차이로만 보고 남겨 두었는데, 독립 검토가 메일이 두 통 나간다는 것을 짚었다.

## 갈래에 넘기는 약속

0단계가 끝나면 갈래의 상세 계획이 그대로 옮겨 적는 것이다.

- 서비스 함수 다섯 개와 조회 함수 다섯 개의 모양(6~10번), 예외와 응답의 모양(2번), 오류의 키와 코드("공통 약속"의 표).
- API 본문의 입력란 이름은 오류의 키와 같다: `course`, `name`, `email`, `address`, `contact_date`, `consented`. 수정은 `name`, `email`, `address`, `contact_date`, `status`, `note`.
- 길이의 한도는 모델에서 읽는다: 이름 100, 주소 255, 메모 500.
- 주소, 뷰 클래스의 이름, 주소의 이름, 작업의 이름(12번).
- 테스트 도구: `queued_tasks`, `run_concurrently`, `staff`, `staff_client`, `tests/factories.py`의 `make_user`, `make_course`, `make_application`, `make_notice`.
- 화면 도구: `templates/base.html`의 블록, `api.request`, `api.fieldErrors`, `api.message`.

## 구현하면서 달라진 것

계획을 쓴 뒤 구현하면서 정한 것이다. 위의 본문과 다르면 이 절이 맞다.

| 번호 | 달라진 것 | 이유 | 틀렸다면 드는 비용 |
|---|---|---|---|
| R1 | `Makefile`이 `.env`가 있으면 그 값을 명령에 넘긴다(`-include .env`, `export`) | 이 컴퓨터의 5432를 다른 PostgreSQL이 쓰고 있었다. `POSTGRES_PORT` 하나로 컨테이너의 포트와 테스트를 함께 옮긴다 | `.env`에 적은 값이 `make`의 모든 명령에 들어간다. `uv run pytest`를 직접 부르면 `.env`를 읽지 않는다(`AGENTS.md`에 적었다) |
| R2 | 의존성에 `packaging`을 더했다 | kombu의 Redis 전송이 가져오는데 kombu가 의존성으로 적지 않았다. 개발 도구에만 딸려 와서 테스트는 통과하고, 운영 이미지에서 워커와 스케줄러가 뜨지 않았다. 14번의 실제 실행에서 찾았다 | 없음 |
| R3 | ruff가 `docs/`를 보지 않는다 | 형식 도구가 문서 안의 코드 조각을 고쳤다 | 없음 |
| R4 | 인덱스 이름: `notice_pending_idx`, `application_contact_date_idx`, `application_created_at_idx` | Django의 인덱스 이름은 30자까지다 | 없음 |
| R5 | 안내의 상태 표를 `tests/applications/notice_cases.py`에 두고 `test_notice_state`와 `test_manual_notice`가 함께 쓴다. `tests/applications/conftest.py`가 오늘을 2026-03-10으로 고정한다(`frozen_today`) | 값, 필터, 여러 건 발송이 같은 표를 본다 | 없음 |
| R6 | 오류 응답: 429에 `Retry-After` 헤더를 붙인다. DRF의 `AuthenticationFailed`와 Django의 `PermissionDenied`도 403 `forbidden`이다. CSRF 실패도 같은 본문이다 | DRF의 세션 인증은 CSRF 실패를 `PermissionDenied`로 던진다 | CSRF 실패와 로그인하지 않음의 문구가 같다. 화면에서 구분이 필요해지면 코드를 나눈다 |
| R7 | Nginx와 Gunicorn의 접근 로그에 쿼리 문자열을 남기지 않는다 | 목록의 검색어(`q`)에 이름이나 이메일이 들어 있다(spec 5절 "개인정보가 다른 곳에 남지 않게 하는 규칙") | 접근 로그로 필터 조건을 볼 수 없다 |
| R8 | `compose.yaml`이 `./secrets`를 `/app/secrets`로 붙인다(읽기 전용). `secrets/`는 git이 보지 않는다. `NUM_PROXIES` 환경변수(기본 1) | Sheets의 키 파일을 웹 서버와 워커에 주는 자리. 요청 수 제한이 Nginx의 주소가 아니라 요청자의 주소를 세게 한다 | 프록시가 한 대가 아닌 환경에서는 `NUM_PROXIES`를 고쳐야 한다 |
| R9 | 계획에 없던 테스트를 더했다. 수정의 오류를 모아서 던지는지, `updated_at`이 바뀐 때만 갱신되는지, 완료와 날짜 변경을 함께 보낸 경우, 수동 요청 뒤 새 날짜의 예약, 거절하는 순서, 하루 한도가 결과와 무관한지, `request.GET`을 그대로 받는지 | 구현하면서 경계가 드러났다 | 없음 |
| R10 | 테스트를 먼저 쓰고 실패를 본 뒤 구현했다. 다만 대부분의 "실패"는 구현이 없어서 난 import 오류였다. 잠금을 뺐을 때 APP-05의 테스트가 실패하는 것만 따로 확인했다. 13번의 테스트는 이미 있던 스크립트를 보는 것이라 처음부터 통과했고, 대신 위반을 넣은 짝 테스트로 확인했다 | | 테스트가 규칙을 제대로 보는지는 독립 검토에서 다시 본다 |
| R11 | `request_manual_notice`가 신청 행에 더해 그 신청의 안내 기록도 잠근다 | 독립 검토의 지적. 발송 작업은 기록의 행을 잡고 보낸다. 자동 안내가 나가는 중에 수동 요청이 들어오면 방금 나간 안내를 보지 못하고 확인 없이 한 번 더 보냈다. 이제 발송이 끝나기를 기다린 뒤 "이미 보낸 신청"으로 거절한다(`test_mail07_request_waits_for_sending_in_progress_then_requires_confirmation`) | 수동 요청이 기록을 잡은 짧은 동안 발송 작업은 그 기록을 넘기고 10분 뒤에 다시 집는다 |
| R12 | 본문을 읽지 못한 요청(DRF의 `ParseError`)도 `{"errors": {"non_field_errors": [...]}}`로 답한다 | 독립 검토의 지적. 400의 모양이 둘이 됐다(spec 7절) | 없음 |
| R13 | `compose.yaml`이 PostgreSQL과 Mailpit의 포트를 `127.0.0.1`에만 연다 | 독립 검토의 지적. DB의 비밀번호가 알려진 기본값이고 Mailpit에는 신청자의 주소가 있다 | 다른 컴퓨터에서 Mailpit을 볼 수 없다 |
| R14 | `_sync_contact_notice`가 대기 중인 수동 요청의 기준 날짜를 신청의 지금 연락 가능 날짜에 맞춘다 | 검토에서 정했다. 수동 요청이 대기 중일 때 날짜를 바꾸면 수동으로 한 통, 새 날짜에 자동으로 한 통이 나갔다. spec 8절에 적었다. "수동 요청을 건드리지 않는다"는 기준 날짜 하나를 빼고 그대로다 | 수동으로 보낸 한 통은 새 날짜의 안내로 기록된다. 그 뒤에 이전 날짜로 되돌리면 이전 날짜는 보낸 적이 없는 날짜라서 자동 안내가 다시 예약된다. "날짜마다 한 번"(spec 8절)과 같은 동작이다 |

### C 갈래에 넘기는 약속(발송)

- 발송 함수는 안내 기록의 행을 잠그고(`select_for_update(skip_locked=True)`) 그 잠금을 결과를 적을 때까지 쥔다. 수동 요청은 이 잠금이 풀리기를 기다린다(R11). 잠금을 먼저 풀고 결과를 나중에 적으면 R11이 막은 중복이 다시 열린다.
- 발송 함수는 신청 행을 잠그지 않는다. 수동 요청은 신청, 기록의 순서로 잠근다. 발송이 신청 행을 잠그면 순서가 엇갈려 교착이 생길 수 있다.

### 독립 검토에서 고치지 않고 남긴 것

| 지적 | 판단 |
|---|---|
| APP-01의 동시성 테스트가 결정적이지 않다. 두 스레드가 사전 검사를 함께 통과해야 고유 제약의 처리를 탄다. 수정 쪽의 같은 처리는 테스트가 없다 | 남긴다. 어느 경로를 타든 결과(하나만 접수)는 확인된다. 제약의 처리만 따로 보려면 사전 검사를 건너뛰게 하는 테스트가 필요하다 |
| 중복이 아닌 `IntegrityError`를 그대로 올린다. PostgreSQL의 검사 제약 오류에는 행의 값이 들어 있어, 처리되지 않은 예외의 로그에 개인정보가 실릴 수 있다 | 남긴다. 지금 걸릴 수 있는 제약은 이메일 소문자 하나이고, 서비스가 소문자로 바꾼 뒤 저장한다. 걸리는 입력을 찾지 못했다. 통합 단계의 "로그에 개인정보가 없는지" 점검에서 다시 본다 |
| 여러 건 발송의 100건 한도를 중복을 뺀 뒤에 센다 | 남긴다. 건너뛴 수도 같은 기준이다. 요청 본문의 길이 제한은 B의 시리얼라이저가 건다 |
| 신청 상세에 쓸 이력과 안내 기록의 조회 함수가 없다 | B의 상세 계획에서 정한다. 필요하면 공통 담당이 `selectors.py`에 더한다 |
| `ObjectDoesNotExist` 전체를 404로 바꾼다. 다른 모델의 조회 실수가 404로 가려질 수 있다 | 남긴다. plan 3절의 약속("모델의 `DoesNotExist`는 404")이다 |
| 기본 비밀 키로 `DEBUG=0`이 뜬다. 쿠키의 보안 설정과 `SECURE_PROXY_SSL_HEADER`를 켤 환경변수가 없다 | 남긴다. 비밀값 없이 떠야 한다(spec 2절). 운영의 설정은 `docs/aws.md`(F)가 다룬다. 설정에 환경변수를 더하는 일은 통합 단계에서 한다 |
| `axllent/mailpit:latest`의 버전이 고정되지 않았다 | 남긴다. 통합 단계에서 고정한다 |
| `ExportJob.filters`의 허용 키를 `save()`에서만 막는다 | 남긴다. D의 서비스가 유일한 쓰기 경로다 |
| 로그인 시도 횟수 제한이 없다 | spec이 요구하지 않는다. README의 "알려진 한계"(F)에 적는다 |
| CSRF 실패의 403 문구가 로그인하지 않은 경우와 같다 | R6에 적었다 |

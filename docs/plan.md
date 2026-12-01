# 구현 계획

`docs/spec.md`의 요구사항을 어떤 구조로, 어떤 순서로 만드는지의 기준 문서다. 규칙의 원문은 `docs/spec.md`에 있고, 이 문서는 규칙을 다시 적지 않고 절을 가리킨다.

## 1. 진행 방식

세 단계로 진행한다.

| 단계 | 내용 | 방식 |
|---|---|---|
| 0단계 | 프로젝트의 뼈대, 모델, 서비스와 조회 함수, 실행 환경, 하네스 | 한 브랜치에서 순서대로 |
| 갈래 A~F | 화면, API, 메일 발송, 내보내기, 샘플 데이터, 문서 | 갈래마다 작업 트리와 브랜치를 따로 두고 동시에 |
| 통합 | 전체 실행 확인, 독립 검토, 제출 전 점검 | 한 브랜치에서 순서대로 |

0단계가 모델과 업무 규칙(서비스, 조회 함수)을 끝까지 만든다. 갈래는 그 위에 가장자리(화면, API, 작업, 외부 연동)를 붙인다. 갈래끼리는 서로의 코드를 부르지 않고 0단계의 함수만 부르므로 동시에 진행할 수 있다.

### 진행 상태

| 단계 | 브랜치 | 상태 |
|---|---|---|
| 0단계 | `feat/foundation` | 완료. 풀 리퀘스트 1번으로 합쳤다. 상세 계획은 `docs/plans/0-foundation.md` |
| A 포털 | `track/a-portal` | 완료. 풀 리퀘스트 6번으로 합쳤다(`186f418`). 상세 계획은 `docs/plans/a-portal.md` |
| B 관리자 화면 | `track/b-backoffice` | 완료. 풀 리퀘스트 8번으로 합쳤다(`765c29c`). 상세 계획은 `docs/plans/b-backoffice.md` |
| C 메일 | `track/c-mail` | 완료. 풀 리퀘스트 5번으로 합쳤다(`18f5e87`). 상세 계획은 `docs/plans/c-mail.md` |
| D 내보내기 | `track/d-exports` | 완료. 풀 리퀘스트 7번으로 합쳤다(`998d425`). 상세 계획은 `docs/plans/d-exports.md` |
| E 샘플 데이터 | `track/e-demo` | 완료. 풀 리퀘스트 2번으로 합쳤다 |
| F 문서 | `track/f-docs` | 완료. 풀 리퀘스트 18번으로 합쳤다(`0909183`) |
| 통합 | `fix/…` | `feat/integration` 브랜치는 만들지 않았다. 통합의 일(갈래의 검토와 합치기, 독립 검토에서 나온 수정)은 `fix/…` 브랜치의 풀 리퀘스트 9~17번, 19번으로 했다. 남은 확인은 6절에 있다 |

갈래 A~D의 상세 계획은 0단계가 끝난 뒤 공통 담당이 `docs/plans/`에 쓴다. 0단계가 끝나야 갈래가 부를 함수의 정확한 모양이 정해지기 때문이다. 네 갈래는 담당 경로가 겹치지 않고 서로의 코드를 부르지 않으므로 동시에 진행하고, 합칠 때만 순서대로 하나씩 합친다. E와 F는 상세 계획을 쓰지 않는다. 5절의 내용이 계획이고, 넘기고 합치는 절차도 가볍다(`AGENTS.md`의 "완료 조건").

합치는 순서는 E, A, B, C, D, F다. 샘플 데이터가 먼저 들어가야 뒤의 갈래를 화면에서 확인할 수 있다. 풀 리퀘스트는 한 번에 하나씩 합친다.

## 2. 기술 구성

| 영역 | 선택 |
|---|---|
| 언어, 프레임워크 | Python 3.13, Django 5.2 LTS, Django REST Framework, drf-spectacular |
| DB | PostgreSQL 17 |
| 작업 큐 | Celery, Redis. 안내 메일의 발송에 쓴다. Sheets 내보내기는 요청 안에서 실행한다 |
| 웹 서버 | Nginx, Gunicorn(스레드 방식 워커) |
| 화면 | Django 템플릿, 순수 JavaScript, CSS |
| 외부 연동 | gspread, google-auth |
| 실행 환경 | Docker Compose |
| 의존성 관리 | uv. 잠금 파일을 저장소에 넣고 CI와 Docker가 같은 파일을 쓴다 |
| 테스트와 검사 | pytest, pytest-django, time-machine, ruff, import-linter, GitHub Actions |

- 환경에 따라 달라지는 값(DB 접속 정보, 허용 호스트, 메일 설정, 비밀값, Sheets 설정)은 환경변수로 받고 `.env.example`을 둔다. 비밀값은 저장소에 넣지 않는다.
- 실행 기록(django-celery-results)과 점검 명령(django-health-check)은 넣지 않는다. 정기 작업의 실행 기록과 이상 표시를 만들지 않기로 했다(`docs/spec.md` 2절).

### 컨테이너

`nginx`, `web`(Gunicorn), `worker`(Celery), `scheduler`(Celery beat), `init`(일회성 초기화), `db`(PostgreSQL), `redis`, `mailpit`.

| 순서 | 내용 |
|---|---|
| 기반 서비스 | PostgreSQL과 Redis가 상태 확인을 통과한다 |
| 초기화 | `init`이 마이그레이션, 샘플 데이터 적재(`SEED_DEMO`가 켜져 있을 때. compose의 기본값은 켬), 정적 파일 수집을 실행하고 끝난다 |
| 애플리케이션 | `init`이 성공한 뒤 `web`, `worker`, `scheduler`가 시작한다 |

- 워커나 스케줄러가 먼저 떠서 아직 없는 표를 조회하는 일을 막는다.
- Dockerfile은 여러 단계 빌드로 만들고 루트가 아닌 사용자로 실행한다.
- Nginx는 정적 파일과 업로드 이미지의 제공, 요청 크기 제한, 보안 헤더를 맡는다.
- Gunicorn의 워커 수와 스레드 수, Celery의 동시 실행 수, DB 연결 수는 함께 정하고 근거를 설정 파일에 적는다.
- 접속 주소: 포털과 관리자 화면은 `http://localhost:8000/`, Mailpit은 `http://localhost:8025/`.

## 3. 구조

### 앱의 층

앱은 층을 이루고, 위의 앱만 아래의 앱을 가져온다. 같은 층끼리는 가져오지 않는다. 모델의 외래 키도 같은 방향이다.

| 층 | 앱 | 가진 것 |
|---|---|---|
| 1 | `demo` | 샘플 데이터 명령과 샘플 이미지 |
| 2 | `portal`, `backoffice` | 화면. 모델이 없고 뷰와 주소만 가진다 |
| 3 | `exports` | 신청을 읽어 Sheets로 내보내는 일, 내보내기 작업 기록 |
| 4 | `applications` | 신청, 상태 이력, 안내 기록, 서비스, 조회 함수, 신청 API, 발송 작업 |
| 5 | `courses`, `notifications` | 교육과 교육 조회 API / 메일 한 통을 보내는 도구 |
| 6 | `accounts` | 담당자 계정, 로그인, 접근 검사 |
| 7 | `common` | 서비스 예외, API 오류 응답, 상태 확인 미들웨어 |

- 코드의 import는 `.importlinter`의 층 계약이 검사한다. 그 검사가 보지 못하는 모델의 외래 키는 구조 테스트가 같은 순서로 검사한다.
- 안내 기록(`ContactNotice`)은 신청 앱에 있다. 신청을 외래 키로 가리키고, 신청을 쓰는 서비스가 같은 트랜잭션에서 예약을 맞추기 때문이다. `notifications`는 "메일을 보내는 방법"만 가진 도구이고 신청을 모른다. 도구는 아래에, 그 도구를 쓰는 업무는 위에 둔다.
- 앱의 경계는 크기가 아니라 의존의 방향으로 정한다. 한 트랜잭션으로 묶이는 것은 한 앱에 둔다.

### 계층별 책임

| 계층 | 맡는 일 |
|---|---|
| 뷰, 권한 클래스 | 인증, 요청과 응답의 처리. 규칙을 두지 않는다 |
| 시리얼라이저 | 필수 항목, 자료형, 길이, 이메일 형식, 허용된 입력 항목 |
| 서비스 | 신청 가능 여부, 중복, 수정, 상태 변경과 이력, 삭제, 안내 예약, 수동 발송 요청 |
| 조회 함수 | 검색, 필터, 정렬, 안내의 상태, 지금 보낼 기록 |
| 모델의 메서드 | 한 행의 값만으로 답하는 규칙(모집 중인지, 실패의 종류) |

- 화면, API, 정기 작업이 같은 서비스 함수를 부른다.
- API 뷰는 `APIView`다. 입력의 시리얼라이저는 일반 `Serializer`이고 저장은 서비스가 한다. 출력에는 `ModelSerializer`를 써도 된다. 뷰의 메서드마다 `@extend_schema`로 요청과 응답을 적고, `tests/config/test_api_docs.py`가 문서 생성에 경고가 없는지 본다.
- 관리자 화면의 목록, 목록 API, Sheets가 같은 조회 함수를 쓴다. 경로마다 필터의 동작이 달라지지 않는다.
- 계층을 넘나드는 규칙(신청을 서비스와 조회 함수로만 다룬다, 서비스는 큐와 메일을 건드리지 않는다)은 `AGENTS.md`의 "핵심 원칙"에 있고, 구조 테스트가 확인한다.

### 파일 구성

```text
AGENTS.md, CLAUDE.md, README.md, Makefile, pyproject.toml, uv.lock
Dockerfile, compose.yaml, .env.example, .gitignore, .importlinter
docker/nginx/default.conf, docker/gunicorn.conf.py, docker/init.sh
manage.py
config/
  settings.py          설정 전체. 환경변수로 받는다
  urls.py              주소 설정. 갈래별 주소 파일을 불러온다
  celery.py            Celery 앱과 정기 작업의 스케줄
  wsgi.py
common/
  errors.py            서비스 예외(ValidationFailed, Conflict)
  api.py               예외를 API 응답으로 바꾸는 처리
  middleware.py        HealthCheckMiddleware
accounts/
  models.py            User
  forms.py             로그인 폼
  access.py            StaffRequiredMixin, IsStaff
  urls.py              로그인, 로그아웃
courses/
  models.py            Course, CurriculumItem
  api.py, serializers.py, api_urls.py        교육 조회 API (A)
applications/
  models.py            Application, ApplicationStatusLog, ContactNotice
  services.py          접수, 수정, 삭제, 안내 예약 맞추기, 수동 발송 요청
  selectors.py         목록과 상세의 조회, 안내의 상태, 지금 보낼 기록
  api/public.py, public_urls.py, serializers_public.py     공개 접수 (A)
  api/manage.py, manage_urls.py, serializers_manage.py     담당자 전용 관리 (B)
  mailing.py           안내 한 건의 발송 (C)
  tasks.py             발송의 작업 (C)
  management/commands/ 정기 작업의 관리 명령 (C)
notifications/
  mail.py              메일 한 통을 보내는 함수 (C)
exports/
  models.py            ExportJob
  services.py, sheets.py, api.py, serializers.py, urls.py   (D)
  templatetags/        내보내기 조각의 템플릿 태그 (D)
portal/                포털의 화면 (A)
backoffice/            관리자 화면 (B)
demo/management/commands/seed_demo.py, demo/images/   (E)
templates/base.html, templates/{portal,backoffice,registration,exports,notifications}/
static/shared/, static/{portal,backoffice,exports}/
scripts/check_ownership.sh, scripts/check_harness.py, scripts/hooks/, scripts/ownership/
tests/
  conftest.py, factories.py     공용
  config/ common/ accounts/ models/ applications/ harness/     0단계
  portal/ backoffice/ notifications/ exports/ demo/            갈래
docs/spec.md, docs/plan.md, docs/verification.md, docs/plans/, docs/aws.md, docs/ai-usage.md
```

### 모델

| 모델 | 주요 항목 | 제약과 비고 |
|---|---|---|
| User | 이메일(로그인 ID), 이름, 활성 여부 | 처음부터 커스텀 사용자 모델. 이메일은 소문자로 저장하고 고유(소문자는 검사 제약으로도 막는다). 역할과 관리자 표시가 없다 |
| Course | 제목, 슬러그, 한 줄 소개, 설명, 대표 이미지, 공개 여부, 모집 마감일(필수) | 슬러그 고유. `is_open_on(날짜)`, `last_contact_date()`, `last_application_day()` |
| CurriculumItem | 교육, 순서, 제목, 설명 | (교육, 순서) 고유. 교육과 함께 지워진다 |
| Application | 교육, 이름, 이메일, 주소, 연락 가능 날짜, 상태, 동의 시각, 생성·수정 시각 | (교육, 이메일, 연락 가능 날짜) 고유. 같은 신청이 동시에 두 번 들어오는 것을 막는다. "진행 중인 신청은 하나"는 서비스가 검사한다(날짜에 따라 달라지는 값이라 제약으로 적을 수 없다). 이메일은 소문자(검사 제약). 교육은 신청이 있으면 지울 수 없다(PROTECT) |
| ApplicationStatusLog | 신청, 이전 상태, 새 상태, 바꾼 사람, 메모(선택), 시각 | 신청과 함께 지워진다(CASCADE) |
| ContactNotice | 신청, 기준 날짜, 구분(자동/수동), 요청한 담당자(수동만), 상태(대기/발송 완료/실패/취소), 시도 횟수, 생성 시각, 마지막 시도 시각, 발송 시각, 오류 종류 | 자동은 (신청, 기준 날짜) 고유. 대기 중인 수동은 신청마다 하나(부분 고유). 수동이면 요청자가 있고 자동이면 없다(검사 제약). 수동의 기준 날짜는 요청한 때의 연락 가능 날짜다. 대기 기록만 담는 부분 인덱스. 신청과 함께 지워진다. 받는 주소와 본문은 저장하지 않는다 |
| ExportJob | 요청자, 필터 조건, 스프레드시트 ID, 상태(실행중/완료/실패), 내보낸 행 수, 결과 주소, 오류 종류, 생성·시작·완료 시각 | 실행중인 작업은 스프레드시트마다 하나(부분 고유 제약). 내보내기를 요청 안에서 실행하므로 기록은 실행중으로 만들어진다 |

- 담당자 계정을 가리키는 외래 키(바꾼 사람, 요청자)는 계정의 삭제를 막는다(PROTECT).
- 신청에는 삭제 표시가 없다. 삭제는 행을 지우고, 상태 이력과 안내 기록이 함께 지워진다.

### 0단계가 만드는 함수

갈래는 이 함수들을 부른다. 모양은 0단계에서 확정하고, 갈래의 상세 계획이 그대로 옮겨 적는다.

**`applications/services.py`**

| 함수 | 하는 일 |
|---|---|
| `create_application(*, course_slug, name, email, address, contact_date, consented)` | 접수와 안내 예약(spec 5절, 8절) |
| `update_application(*, application_id, actor, changes, note="")` | 내용 수정과 상태 변경, 이력, 예약 맞추기 |
| `delete_application(*, application_id, actor)` | 신청과 그 이력, 안내 기록을 지우고 번호와 지운 사람을 로그에 남긴다 |
| `request_manual_notice(*, application_id, actor, confirm_resend=False)` | 수동 발송 요청 한 건 |
| `request_manual_notices(*, application_ids, actor)` | 여러 건. `ManualNoticesResult(requested, skipped)`를 돌려준다 |
| `_sync_contact_notice(application)` | 자동 예약을 신청의 지금 값에 맞춘다. 접수와 수정이 부른다 |

**`applications/selectors.py`**

| 함수 | 하는 일 |
|---|---|
| `list_applications(filters=None, *, today=None)` | 필터, 검색, 정렬을 적용한 쿼리셋. `mail` 조건을 포함한다. 쿼리 문자열의 값을 그대로 받아(`request.GET`도 된다) 여기서 해석하고 검증한다. 잘못된 값은 `ValidationFailed`. 정렬은 `ORDERING_CHOICES`, 안내 조건은 `MAIL_FILTERS` |
| `with_notice_state(queryset, today=None)` | 신청마다 주석 둘을 붙인다. `notice_state_value`(안내의 상태), `notice_error_kind`(지금 날짜의 가장 최근 실패의 오류 종류). 안내의 상태를 정하는 식은 여기 한 곳에만 있다. 목록과 한 건 조회에는 이미 붙어 있다 |
| `get_application(application_id)` | 신청 한 건. 교육과 주석이 함께 온다. 없으면 `Application.DoesNotExist` |
| `status_logs_of(application)`, `contact_notices_of(application)` | 신청 한 건의 상태 이력과 안내 기록. 최근 것이 먼저이고 담당자가 함께 온다. 신청 상세가 쓴다 |
| `notice_state(application, today=None)` | 안내의 상태 한 값(spec 8절). 문구는 `NOTICE_STATE_LABELS` |
| `contact_notices_due_for_sending(*, now=None)` | 지금 보낼 기록 |

**`ContactNotice`의 메서드**: `max_attempts()`, `record_success(now=None)`, `record_failure(error_kind, now=None)`, `failure_tone()`. 목록처럼 기록 없이 오류 종류만 있을 때는 `applications.models.failure_tone_of(error_kind)`를 쓴다. 문구는 `FAILURE_TONE_LABELS`.

**교육**: `Course.objects.published()`, `Course.is_open_on(날짜)`(마감일에서 계산한다. 공개 여부는 따로 본다), `Course.objects.open_on(날짜)`(같은 식의 쿼리), `Course.objects.in_list_order(날짜)`(목록의 순서).

**예외**(`common/errors.py`): `ValidationFailed(입력란별 문구)`는 400, `Conflict(코드, 문구, 부가 값)`는 409, 모델의 `DoesNotExist`는 404가 된다. 입력란에 속하지 않는 오류의 이름은 `NON_FIELD`다. 응답의 모양은 spec 7절에 있다. CSRF 검사에 걸린 API 요청은 `common.api.csrf_failure`가 다른 403과 같은 본문으로 답한다(설정의 `CSRF_FAILURE_VIEW`).

**설정값**: `LOGIN_FAILURE_LIMIT=10`, `LOGIN_FAILURE_WINDOW_SECONDS=600`(워커마다), `CONTACT_NOTICE_SEND_HOUR=8`, `CONTACT_NOTICE_MAX_ATTEMPTS=3`, `CONTACT_NOTICE_RETRY_MINUTES=5`, `CONTACT_DATE_MAX_DAYS=90`, `MANUAL_NOTICE_DAILY_LIMIT=3`, `MANUAL_NOTICE_BULK_LIMIT=100`, `SHEETS_EXPORT_MAX_ROWS=2000`, `EXPORT_STALE_MINUTES=2`, `APPLICATION_THROTTLE_RATE="100/hour"`(워커마다), `GOOGLE_SHEETS_SPREADSHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_FILE`.

## 4. 0단계

브랜치 `feat/foundation`. 작업마다 테스트를 먼저 쓰고, 실패를 본 뒤 구현한다. 작업 하나가 커밋 하나 이상이다.

| 순서 | 작업 | 만드는 것 | 확인 |
|---|---|---|---|
| 1 | 프로젝트 뼈대 | `pyproject.toml`, `uv.lock`, `manage.py`, `config/`, 앱 아홉 개의 빈 뼈대, `.importlinter`, `.gitignore`, `.env.example`, `Makefile`의 나머지 명령, `compose.yaml`의 `db`(테스트가 쓴다) | `make lint`, 설정 테스트(시간대, 허용 호스트, 설정값) |
| 2 | 공통 | `common/errors.py`, `common/api.py`, `common/middleware.py` | 예외별 응답 형태, `/healthz`가 어떤 호스트로 와도 200 |
| 3 | 계정 | `User`, 로그인 폼, `StaffRequiredMixin`, `IsStaff`, 로그인·로그아웃 주소 | AUTH-01, AUTH-02 |
| 4 | 교육 모델 | `Course`, `CurriculumItem`, `is_open_on` | APP-03의 모델 부분, 고유 제약 |
| 5 | 신청 모델 | `Application`, `ApplicationStatusLog`, `ContactNotice`, 제약과 인덱스, 모델의 메서드 | APP-01과 MAIL-01의 DB 제약 |
| 6 | 접수와 예약 | `create_application`, `_sync_contact_notice` | APP-01~03, MAIL-02, MAIL-03 |
| 7 | 수정과 상태 변경 | `update_application` | APP-02, APP-04, APP-05(서로 다른 DB 연결로 동시 실행), MAIL-03 |
| 8 | 삭제 | `delete_application` | DATA-01 |
| 9 | 조회 | `list_applications`, `get_application`, `notice_state`, `contact_notices_due_for_sending` | MAIL-05, MAIL-06(상태별 표 하나로 값과 필터를 함께 확인) |
| 10 | 수동 발송 요청 | `request_manual_notice`, `request_manual_notices` | MAIL-07 |
| 11 | 내보내기 작업 모델 | `ExportJob`과 부분 고유 제약 | EXPORT-03의 DB 제약 |
| 12 | 주소와 자리 | `config/urls.py`, 갈래가 채울 주소 파일과 뷰 클래스의 이름, `config/celery.py`의 스케줄, 발송 작업의 자리 | 주소마다 연결된 뷰 클래스, OPS-02(스케줄의 이름마다 등록된 작업) |
| 13 | 구조 테스트 | 층의 순서(import 계약과 외래 키), 신청의 직접 조회 금지, 서비스가 큐와 메일을 건드리지 않음, 담당 경로가 겹치지 않음, 로그에 개인정보가 없음 | `tests/harness/`, DATA-02 |
| 14 | 실행 환경 | `Dockerfile`, `compose.yaml`, `docker/`, 기본 템플릿과 공용 CSS·JavaScript(`static/shared/api.js`는 CSRF 토큰을 붙여 API를 부른다) | `make up` 뒤 `/healthz` 200, 워커에 작업 등록, Redis를 내린 채 접수와 예약 |
| 15 | CI | `.github/workflows/ci.yml`(`make check`, 갈래 브랜치의 담당 경로 검사) | 풀 리퀘스트에서 통과 |
| 16 | 문서 맞추기 | `docs/verification.md`의 표에 테스트 파일 이름과 검증 기록, `AGENTS.md`의 명령과 원칙 | `make check` |

0단계의 규칙:

- 12번에서 만든 주소와 뷰 클래스의 이름은 갈래가 바꾸지 않고 내용만 채운다. 자리 표시 뷰를 확인하는 테스트는 응답이 아니라 연결된 클래스를 본다. 갈래가 구현해도 깨지지 않는다.
- 테스트는 실제 PostgreSQL에서 돈다. 테스트 DB의 이름은 작업 폴더의 이름에서 만들어, 여러 갈래가 동시에 돌려도 겹치지 않는다.
- 테스트는 큐 등록을 가로채 실제 Redis에 넣지 않는다(`tests/conftest.py`의 픽스처).
- 0단계가 끝나는 조건: `make check` 통과, 14번의 실행 확인을 `docs/verification.md`에 기록, 독립 검토(구현하지 않은 검토자가 브랜치 전체를 읽는다)의 지적 반영.

## 5. 갈래

갈래가 고칠 수 있는 경로는 `scripts/ownership/<글자>.txt`에 있고, 그 밖의 파일을 다루는 방법은 `AGENTS.md`의 "누가 무엇을 고치는가"에 있다.

### A. 포털

- **만드는 것**: 교육 목록과 교육 소개 화면, 신청 폼(페이지 이동 없이 제출), 교육 조회 API, 공개 접수 API.
- **부르는 것**: `create_application`, `Course`의 쿼리셋.
- **규칙**: spec 4절, 5절의 "기본"과 "자동 제출 줄이기", 6절의 포털, 7절.
- **테스트**: 공개된 교육만 보임(COURSE-01), 접수의 응답 형태와 오류 표(APP-01~03의 API 쪽), 요청 수 제한(APP-06), 비회원 접수의 CSRF 검사, 마감된 교육의 화면.
- **실제로 볼 것**: 좁은 화면과 넓은 화면의 배치, 오류가 입력란 옆에 뜨는지, 성공 뒤 폼 자리가 바뀌는지. 갈래가 개발 서버로 띄워 보고 다듬는다(상세 계획의 5번 작업). 개발 서버(`DJANGO_DEBUG=1`)에서는 Django가 `/media/`를 준다.

### B. 관리자 화면

- **만드는 것**: 로그인 화면, 신청 목록(검색, 필터, 정렬, 페이지, 상태 바로 바꾸기, 여러 건 안내 발송), 신청 상세(수정, 이력, 안내 기록, 안내 보내기, 확인 창을 거치는 삭제), 담당자 전용 신청 API.
- **부르는 것**: `list_applications`, `get_application`, `notice_state`, `update_application`, `delete_application`, `request_manual_notice`, `request_manual_notices`.
- **규칙**: spec 3절, 5절, 6절의 관리자 화면과 "변경 뒤 목록의 일관성", 7절, 8절의 "안내의 상태"와 수동 발송.
- **테스트**: 로그인하지 않은 접근(AUTH-01의 API와 화면), 목록의 파라미터와 오류 표, 수정·삭제의 응답과 지운 번호의 404, 수동 발송의 202와 409 셋(MAIL-07의 API 쪽), 목록 조각의 갱신.
- **D와 만나는 곳**: 내보내기 영역은 D의 템플릿 조각(`templates/exports/_panel.html`)을 끼워 넣는다. 조각의 이름은 0단계가 정한다. B는 조각에 값을 넘기지 않는다. 조각은 템플릿 문맥의 `request`만 쓰고, 설정 여부는 자기 템플릿 태그(`exports/templatetags/`)로 읽는다.

### C. 메일

- **만드는 것**: 메일 한 통을 보내는 함수(`notifications/mail.py`), 안내 한 건의 발송(`applications/mailing.py`: 잠금, 발송 직전의 확인, 전송, 결과 기록), 작업 둘(`dispatch_contact_notices`, `send_contact_notice`), 같은 일을 하는 관리 명령, 메일 템플릿.
- **부르는 것**: `contact_notices_due_for_sending`, `ContactNotice`의 메서드.
- **규칙**: spec 8절의 "발송", "재시도와 실패", "날짜가 지난 안내", 9절.
- **테스트**: 같은 기록을 두 번 실행해도 한 통(MAIL-01, 순차와 동시), 발송 직전의 확인 세 가지(MAIL-04), 08시 전후와 날짜가 지난 기록(MAIL-05), 세 번 실패 뒤 실패 표시와 수동의 한 번, 예외의 이름만 저장, 큐에 있는 동안 신청이 지워진 번호는 오류 없이 끝남, 메일 서버의 타임아웃.
- 구현하기 전의 작업 이름을 적어 두던 `tests/notifications/pending_tasks.txt`는 작업이 모두 구현된 뒤 지웠다.

### D. 내보내기

- **만드는 것**: 대상 조회와 열 구성의 함수, Sheets 클라이언트와 가짜 클라이언트, 내보내기를 실행하는 서비스, API, 내보내기 영역의 템플릿 조각과 스크립트.
- **부르는 것**: `list_applications`, `status_label`, `NOTICE_STATE_LABELS`.
- **규칙**: spec 10절, 7절의 오류 표.
- **테스트**: 필터 결과 전체를 담음(EXPORT-01), 수식 방지(EXPORT-02), 진행 중이면 409이고 멈춘 기록은 다음 요청이 정리함(EXPORT-03), 2,000행 상한(EXPORT-04), 설정이 없으면 409이고 버튼이 비활성(EXPORT-05), 일시 오류만 한 번 더 시도, 지우기와 쓰기가 한 번의 요청인지.
- **실제로 볼 것**: 실제 스프레드시트에 쓰기. 통합 단계에서 기록한다.
- 내보내기는 요청 안에서 실행한다. Celery 작업과 정기 작업을 만들지 않는다.

### E. 샘플 데이터

- **만드는 것**: `seed_demo` 명령과 `--reset`, 샘플 이미지(PNG).
- **합칠 때**: `docker/init.sh`가 `seed_demo`를 그대로 실행한다. 명령이 없거나 실패하면 초기화가 실패한다(합치면서 "명령이 있을 때만"의 확인을 지웠다).
- **규칙**: spec 11절.
- **테스트**: 두 번 실행해도 중복이 없음, 담당자가 고친 신청과 비밀번호를 되돌리지 않음, 안내의 여섯 상태가 모두 있음, 날짜가 실행한 날 기준, `--reset`이 샘플 신청만 다시 만듦, 적재 중 메일이 나가지 않음.
- 샘플 신청은 명령 안의 고정된 이메일 목록으로 구분한다. 모델에 샘플 표시를 두지 않는다. 담당자가 샘플 신청의 이메일을 고치면 그 신청은 더는 샘플이 아니다. 다음 실행이 그 이메일의 샘플을 새로 만들고 `--reset`은 고친 신청을 지우지 않는다.
- 이미 있는 교육은 고치지 않는다. 마감일은 처음 만든 날 기준이고 `--reset`도 교육은 다시 만들지 않는다. 모집 마감일은 처음 만든 날로부터 30일에서 120일 사이다. 신청은 모집 마감 8일 전까지 받으므로, 처음 만든 날로부터 22일이 지나면 닫히는 교육이 생기고 112일이 지나면 모두 닫힌다. 그 뒤에 다시 보려면 DB를 비우고 다시 띄운다.

### F. 문서

- **만드는 것**: `README.md`(개요, 실행 방법, 데모 계정, 사용 기술, 설계 의도, 만들지 않은 것과 이유, 알려진 한계), `docs/aws.md`(구성도, 서비스별 선택, SES, 스케줄러를 하나로 유지하는 방법, 모니터링과 알림, 백업, 보유 기간이 지난 신청의 파기, 비용의 어림), `docs/ai-usage.md`(쓴 도구, 맡긴 작업, 결과를 검증한 방법).
- README의 "알려진 한계"에 적을 것: 메일이 나간 직후 결과를 적기 전에 DB나 워커가 멈추면 같은 메일이 한 번 더 나갈 수 있음(운영이라면 요청마다 고유 번호를 받아 중복을 걸러 내는 발송 서비스를 쓴다. SES의 SMTP 접속에 그 기능이 있는지는 확인하지 못했다), 요청 수 제한은 워커마다 따로 세어 한 IP의 상한이 시간당 100~200건임, CAPTCHA 없음(운영에서는 붙인다), Sheets 2,000행(실제 시트로 재지 않은 계산값), 두 담당자가 같은 항목을 고치면 나중에 저장한 값이 남음, 이미 내보낸 시트는 회수하지 못함, 정기 작업의 실행 기록과 이상 표시 없음, 삭제는 되돌릴 수 없음, 보유 기간이 지난 신청을 자동으로 지우지 않음(spec 5절의 "보유 기간").
- F는 다른 갈래가 합쳐진 뒤에 마무리한다. 실행 방법과 화면 설명이 실제와 맞아야 한다.

## 6. 통합

브랜치 `feat/integration`. 갈래가 모두 합쳐진 뒤에 한다.

| 순서 | 작업 | 확인 |
|---|---|---|
| 1~3 | (만들지 않는다) 실행 기록, 이상 표시, 점검 명령. `docs/spec.md` 2절과 9절에 이유와 지금 알 수 있는 길을 적었다. 규칙 OPS-01은 검증 표에서 뺐다 | |
| 4 | 전체 실행 확인: DB를 비우고 `docker compose up`. 포털에서 신청, 관리자 화면에서 수정·삭제, 안내가 Mailpit에 도착, 실제 Sheets | 새 폴더에서 README대로 실행해 확인하고 기록했다(2026-12-01). 실제 Sheets는 시험용 스프레드시트로 따로 확인하고 기록했다 |
| 5 | 장애 확인: Redis를 내린 채 접수, 워커를 내렸다 올린 뒤 그날의 안내, 같은 발송 작업의 동시 실행 | 자동 테스트로만 확인했다. 컨테이너에서 Redis나 워커를 내려 보지는 않았다. README의 "확인하지 못한 것"에 적었다 |
| 6 | 독립 검토: 구현하지 않은 검토자가 `main` 전체를 `docs/spec.md`와 대조 | 전체를 합친 뒤 관점 셋으로 한 번 했고, 나온 결함을 풀 리퀘스트 14~17번, 19번으로 고쳤다. 제출 문서 셋은 따로 코드와 대조했다(18번) |
| 7 | 제출 전 점검(8절) | |

갈래를 합치면서 통합으로 넘긴 것:

- (끝냄) 오류 응답을 문서에 적는 시리얼라이저를 `common/serializers.py`로 모았다.
- 관리 API의 문서에서 문자열로 적어 둔 네 입력란(`from_status`, `to_status`, 안내 기록의 `status`와 `failure_tone`)을 열거형으로 되돌린다. 이름은 `ENUM_NAME_OVERRIDES`에 적는다.
- 정적 파일이 이름에 해시 없이 한 시간 캐시된다. 고친 CSS가 이미 열어 본 브라우저에 최대 한 시간 늦게 닿는다. `ManifestStaticFilesStorage`를 쓸지 정한다.
- (끝냄) 쓰이지 않던 `ExportJob.Status.QUEUED`와 `GET /api/v1/exports/<번호>/`를 지웠다. 큐 방식을 버릴 때 남은 것이었다.
- 실제 Google Sheets 쓰기는 서비스 계정 키와 시험용 시트로 확인했다(`docs/verification.md` 2026-12-01).

독립 검토의 지적 가운데 고치지 않기로 한 것(README의 "알려진 한계"에 함께 적는다):

- "종료"는 연락은 했는데 완료로 바꾸지 못한 신청과 연락하지 못한 신청을 구분하지 못한다. 담당자는 연락을 마친 신청을 그 날짜 안에 완료로 바꿔야 한다.
- 날짜가 지난 뒤에는 연락 가능 날짜를 미룰 수 없다. 신청자가 다시 신청한다.
- 종료된 신청은 자동으로 지워지지 않는다. 담당자가 지우거나 필터로 가려 본다.
- 날짜만 다른 두 신청이 같은 순간에 들어오면 둘 다 접수될 수 있다. 같은 신청이 두 번 들어오는 것은 DB의 제약이 막는다.
- 발송 작업(워커, 스케줄러)이 멈춘 것은 당일에는 화면에 드러나지 않는다. 다음 날 "미발송"으로 보이고 담당자가 수동으로 다시 보낸다. 실행 기록과 이상 표시는 만들지 않았다.
- "발송 완료"는 메일 서버가 받았다는 뜻이다. 반송과 스팸 신고는 알 수 없다.
- 남의 이메일 주소로 신청할 수 있다. 주소의 주인인지 확인하지 않는다. 이름은 받을 글자를 정해 주소와 전화번호를 넣을 수 없게 했다.
- 메일 서버(운영에서는 발송 서비스)가 20분 넘게 응답하지 않으면 그날의 자동 안내는 실패로 남는다. 담당자가 목록의 "실패" 필터로 찾아 다시 보낸다.
- 안내가 실패해도 담당자에게 알림이 가지 않는다. 화면에서 본다.
- 접수에 실패한 사람이 누구인지 로그로 알 수 없다. 신청자가 오류 화면의 문의 번호를 알려 주면 그 번호로 로그를 찾는다.
- 스크립트가 꺼진 브라우저에서는 신청할 수 없다(405). 화면 전용의 변경 경로를 두지 않는다는 원칙의 결과다.
- Sheets의 다시 시도는 1초 뒤 한 번이다. 간격을 늘려 가며 여러 번 하지 않는다. 요청 안에서 실행하므로 전체 마감(25초) 안에서만 한다.
- 목록의 조각 요청을 빠르게 연달아 보내면 늦게 온 응답이 화면에 남을 수 있다. 담당자가 다시 조회하면 맞춰진다.

## 7. 하네스

문서에 적은 규칙을 어떤 시점에 어떤 장치가 확인하는지다.

| 구성 요소 | 역할 | 파일 |
|---|---|---|
| 작업 지침 | 원칙, 명령, 담당의 구분 | `AGENTS.md`(`CLAUDE.md`가 불러온다) |
| 스킬 | 여러 단계로 된 절차의 안내 | `.claude/skills/start-track`, `verify-handoff`, `integrate-track` |
| 검사 스크립트 | 기계가 판정할 수 있는 규칙 | `scripts/check_ownership.sh`, `scripts/check_harness.py`, 구조 테스트, `.importlinter` |
| 훅 | 정해진 시점에 검사를 부름 | 편집 전(`scripts/hooks/check_edit_scope.py`), 명령 실행 전(`scripts/hooks/check_git_command.py`), 커밋 전(`.githooks/pre-commit`). 앞의 둘은 `.claude/settings.json`이 건다 |
| CI | 합칠 코드의 필수 검증 | `.github/workflows/ci.yml` |

| 시점 | 장치 | 확인하는 것 |
|---|---|---|
| 파일을 고치기 직전 | 편집 전 훅 | 그 파일이 갈래의 담당 경로 안인가 |
| 명령을 실행하기 직전 | 명령 실행 전 훅 | 커밋 전 훅을 건너뛰는 커밋인가, 강제 푸시인가, `gh pr merge`의 직접 호출인가 |
| 커밋 직전 | 커밋 전 훅 | `main`에 직접 커밋하는가, 비밀 파일과 키, 담당 경로, 파이썬의 검사와 형식 |
| 넘기기 전 | `verify-handoff` | 담당 경로, 맡은 테스트, `make check` |
| 합칠 때 | `make merge PR=<번호>`(`scripts/merge_pr.py`) | 끝 커밋의 CI가 통과했는가, 브랜치가 지금의 `main`을 담고 있는가 |
| 풀 리퀘스트 | CI | `make check` 전체, 갈래 브랜치의 담당 경로 |
| 합칠 때 | `integrate-track` | 보고와 실제 결과의 대조, 문서에 옮길 것 |

원칙:

- **같은 검사를 여러 곳에 따로 만들지 않는다.** 담당 경로의 판정은 `scripts/check_ownership.sh` 하나가 하고, 편집 전 훅, 커밋 전 훅, CI가 그것을 부른다.
- **스킬은 절차를 안내하고, 규칙을 지키게 하는 것은 검사와 CI다.** 스킬에 업무 규칙과 작업 원칙을 복사하지 않는다. 규칙은 `docs/spec.md`에, 원칙은 `AGENTS.md`에만 있다.
- **훅은 일찍 알려 주는 장치이고 통제의 경계가 아니다.** 편집 전 훅은 셸 명령으로 파일을 바꾸면 거치지 않고, 커밋 전 훅은 건너뛸 수 있다. 그래서 같은 검사를 CI가 다시 한다.
- **검사가 보장하지 못하는 것을 구분한다.** 문서 연결 검사는 테스트가 있다는 것만 확인한다. 테스트가 규칙을 제대로 보는지는 검토와 실행 결과로 판단한다. 메일의 중복 방지는 문자열 검색이 아니라 실제 PostgreSQL에서 작업을 실행한 결과로 확인한다.
- 넣지 않는 것: 작업의 종료를 막는 훅, 편집할 때마다 도는 전체 테스트, 자동 커밋과 병합, 실제 메일이나 Sheets를 부르는 훅.

갈래가 함께 쓰는 자원:

| 자원 | 나누는 방법 |
|---|---|
| 소스 | 갈래마다 git 작업 트리와 브랜치 |
| 테스트 DB | 작업 폴더의 이름으로 테스트 DB의 이름이 달라진다 |
| 컨테이너와 포트 | 갈래는 `make up`을 하지 않는다. DB 컨테이너만 함께 쓰고, 전체 실행은 통합 담당이 한다 |
| 작업 큐 | 테스트는 큐 등록을 가로챈다 |

## 8. 제출 전 점검

브랜치, 커밋, 완료 조건은 `AGENTS.md`에 있다. 아래는 제출하기 직전에 한 번 확인하는 것이다.

- [ ] 비밀값 없이 `docker compose up` 한 번으로 전체 흐름이 열린다.
- [ ] 과제의 필수 4개와 우대 4개가 각각 어디에 있는지 README에서 찾을 수 있다.
- [ ] README의 실행 방법을 새 폴더에서 그대로 따라 해 본다.
- [ ] `docs/verification.md`의 표에 테스트가 없는 규칙이 없다.
- [ ] 저장소에 `.env`, 키 파일, 실제 스프레드시트 ID가 없다. 커밋 기록에도 없다.
- [ ] 로그에 신청자의 이름, 이메일, 주소가 없다.
- [ ] CI가 `main`에서 통과한다.
- [ ] 저장소를 공개로 바꾸고 링크를 회신한다.

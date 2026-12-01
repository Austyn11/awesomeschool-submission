# 교육 신청 관리

교육 기관이 교육을 소개하고, 신청을 받고, 받은 신청을 관리하는 Django 서비스다. 신청자는 로그인 없이 포털에서 교육을 보고 신청한다. 담당자는 관리자 화면에서 신청을 조회, 수정, 삭제하고, 연락 가능 날짜의 안내 메일을 보내고, 목록을 Google Sheets로 내보낸다.

과제의 필수 항목 4개와 우대 항목 4개를 구현했다. 기능의 수보다 운영을 염두에 둔 판단을 보여 주는 것을 목표로 했다. 무엇을 만들지 않았고 무엇이 한계인지는 [LIMITATIONS.md](LIMITATIONS.md)에 적었다.

## 실행

Docker가 있으면 된다. 비밀값이나 설정 파일 없이 뜬다.

```bash
docker compose up --build
```

처음에는 이미지를 만드느라 몇 분 걸린다. `nginx` 컨테이너가 뜨면 아래 주소가 열린다. 이 명령은 터미널을 차지한다. 아래에 나오는 `docker compose exec` 명령은 다른 터미널에서 실행하거나, 처음부터 `-d`를 붙여 띄운다.

| 주소 | 내용 |
|---|---|
| http://localhost:8000/ | 포털(교육 목록, 교육 소개와 신청 폼) |
| http://localhost:8000/manage/ | 관리자 화면. 아래의 데모 계정으로 로그인한다 |
| http://localhost:8000/api/docs/ | API 문서 |
| http://localhost:8025/ | Mailpit. 서비스가 보낸 메일이 여기에 쌓인다. 실제로는 어디에도 나가지 않는다(실제로 보내려면 [INTEGRATIONS.md](INTEGRATIONS.md)) |

주소는 `localhost`로 연다. 다른 기기나 서버의 주소로 열려면 `.env`의 `DJANGO_ALLOWED_HOSTS`에 그 이름을 더한다. API 문서의 화면은 스크립트를 외부(CDN)에서 받으므로 인터넷이 필요하다.

끝낼 때는 `docker compose down`이다. 데이터까지 지우려면 `docker compose down -v`를 쓴다.

### 포트가 겹칠 때

이 컴퓨터에 여는 포트는 셋이다. 겹치면 `.env.example`을 `.env`로 복사해 값을 바꾼다.

| 변수 | 기본값 | 쓰는 곳 |
|---|---|---|
| `WEB_PORT` | 8000 | 포털, 관리자 화면, API |
| `MAILPIT_PORT` | 8025 | Mailpit의 화면 |
| `POSTGRES_PORT` | 54329 | 테스트가 쓰는 DB. 이미 있는 PostgreSQL(5432)과 겹치지 않게 잡았다 |

### 데모 계정

처음 뜰 때 샘플 데이터가 들어간다. 교육 8개(모집 중 7개, 마감 1개), 신청 21건(완료된 뒤 다시 신청한 예 1건 포함), 담당자 계정 1개다.

| 이메일 | 비밀번호 |
|---|---|
| `kim.manager@example.com` | `demo-password-2026` |

저장소에 공개된 값이다. 로컬 실행에만 쓴다. 샘플 데이터는 `SEED_DEMO`가 켜져 있을 때만 들어가고, `compose.yaml`이 기본으로 켠다.

샘플 신청의 날짜는 처음 실행한 날을 기준으로 만든다. 며칠 뒤에 다시 보면 "오늘이 연락 가능 날짜인 신청"이 낡아 있다. 그때는 샘플 신청만 다시 만든다.

```bash
docker compose exec web python manage.py seed_demo --reset
```

모집 중인 교육의 모집 마감일도 처음 실행한 날을 기준으로 한 달에서 넉 달 뒤로 정해진다. 신청은 모집 마감 8일 전까지 받으므로(연락 가능 날짜가 마감 7일 전까지다) 3주쯤 지나면 닫히는 교육이 생긴다. 이 명령은 교육을 다시 만들지 않는다. 교육까지 처음 상태로 돌리려면 `docker compose down -v`로 DB를 비우고 다시 띄운다.

## 둘러보기

1. **포털에서 신청한다.** http://localhost:8000/ 에서 교육을 고르고 신청 폼을 낸다. 페이지 이동 없이 접수되고, 오류는 입력란 옆에 나온다. 같은 교육에 진행 중인 신청이 있는 이메일, 오늘이나 과거의 날짜, 모집 마감 7일 전보다 늦은 날짜는 거절된다.
2. **관리자 화면에서 본다.** 데모 계정으로 로그인하면 신청 목록이 나온다. 검색과 필터를 쓸 수 있고, 표의 머리글에 있는 ▲▼로 여덟 칸을 정렬한다. 목록에서 상태를 바로 바꿀 수 있다. 줄을 누르면 상세에서 내용 수정, 상태 이력, 안내 기록, 삭제를 볼 수 있다.
3. **안내를 보낸다.** 목록을 안내 메일 "실패"로 걸러 한 건을 열고 "안내 메일 발송"을 누른 뒤 확인 창에서 "발송"을 누른다. 몇 초 안에 Mailpit에 메일이 도착하고, 화면이 저절로 바뀌어 안내 기록이 "발송 완료"가 된다. 이미 보낸 신청은 확인 창 뒤에 다시 보낼지를 한 번 더 묻는다. 안내 메일은 한 건씩 보낸다.
4. **자동 안내를 본다.** 연락 가능 날짜가 오늘인 샘플 신청은 안내 메일이 "예정"이다. 한국 시간 오전 8시 이후에 띄웠다면 10분 안에 정기 작업이 보내 Mailpit에 도착하고 "발송 완료"로 바뀐다. 10분을 기다리지 않으려면 아래 명령을 쓴다. 같은 메일이 두 번 나가지 않는다. 오전 8시 전에는 자동 안내가 나가지 않고 이 명령도 같다. 그때는 3번의 수동 발송으로 확인한다.

    ```bash
    docker compose exec web python manage.py send_contact_notices
    ```

5. **미처리와 재신청을 본다.** 목록의 상태 필터에서 "미처리"를 고르면 완료되지 않은 채 교육의 모집 마감일이 지난 신청이 나온다. 열어 보면 입력란이 잠겨 있고 삭제와 안내 메일 발송만 된다. `sample17@example.com`은 연락 가능 날짜가 지났지만 모집 마감 전이라 미처리가 아니고, 날짜와 상태를 고칠 수 있다. `sample16@example.com`을 검색하면 2건이 나온다. 완료된 신청과, 같은 사람이 그 뒤에 다시 낸 신청이다.
6. **내보낸다.** 목록 아래의 내보내기 영역에 "Sheets로 내보내기" 버튼이 있다. 서비스 계정의 키와 스프레드시트를 준비해야 켜진다. 준비하는 방법은 [INTEGRATIONS.md](INTEGRATIONS.md)에 있다. 준비하지 않아도 나머지 기능은 모두 동작한다.
7. **API를 본다.** http://localhost:8000/api/docs/ 에 요청과 응답의 모양이 있다. 공개 API는 교육 조회와 신청 접수이고, 나머지는 담당자 전용이다.

## 과제 항목이 있는 곳

| 과제 항목 | 화면 | 코드 | 규칙 |
|---|---|---|---|
| 필수 1. 교육 소개 페이지 | `/`, `/courses/<슬러그>/` | `portal/`, `templates/portal/`, `courses/` | spec 4절, 6절 |
| 필수 2. 교육 신청 페이지 | 교육 소개 페이지의 신청 폼 | `templates/portal/_application_form.html`, `static/portal/application-form.js` | spec 5절, 6절 |
| 필수 3. 신청 관리 | `/manage/` | `backoffice/`, `applications/services.py`, `applications/selectors.py` | spec 5절, 6절 |
| 필수 4. 백엔드와 API, 자동 안내 메일 | `/api/docs/` | `applications/models.py`, `applications/api/`, `courses/api.py`, `applications/mailing.py`, `applications/tasks.py` | spec 7절, 8절 |
| 우대 1. 관리자 전용 페이지 | `/manage/` | `backoffice/`, `templates/backoffice/` | spec 6절 |
| 우대 2. Google Sheets 내보내기 | 목록 화면의 내보내기 영역 | `exports/` | spec 10절 |
| 우대 3. AWS 사용 계획 | | [docs/aws.md](docs/aws.md) | |
| 우대 4. AI 도구의 사용 내역 | | [docs/ai-usage.md](docs/ai-usage.md) | |

"spec"은 [docs/spec.md](docs/spec.md)다.

## 사용 기술

| 영역 | 선택 |
|---|---|
| 언어, 프레임워크 | Python 3.13, Django 5.2 LTS, Django REST Framework, drf-spectacular |
| DB | PostgreSQL 17 |
| 작업 큐 | Celery, Redis. 안내 메일의 발송에만 쓴다 |
| 웹 서버 | Nginx, Gunicorn |
| 화면 | Django 템플릿, 순수 JavaScript, CSS. 빌드 도구가 없다 |
| 외부 연동 | Google Sheets(gspread, google-auth) |
| 실행 환경 | Docker Compose |
| 테스트와 검사 | pytest, ruff, import-linter, GitHub Actions |

## 구조

![서비스 아키텍처](docs/images/service_architecture.png)

`docker compose up` 한 번으로 뜨는 구성이다. 안내 메일의 예약은 큐가 아니라 PostgreSQL에 있고, 스케줄러는 10분마다 신호만 보낸다. worker가 DB에서 지금 보낼 안내를 조회해 보낸다.

![서비스 흐름](docs/images/service_flow.png)

데이터 모델(ERD), 신청 처리 상태, 안내 메일 발송 상태의 그림은 [ARCHITECTURE.md](ARCHITECTURE.md)에 있다.

## 설계 의도

규칙의 원문은 [docs/spec.md](docs/spec.md), 구조는 [docs/plan.md](docs/plan.md), 규칙과 테스트의 연결은 [docs/verification.md](docs/verification.md)에 있다. 여기에는 판단이 드러나는 곳만 적는다.

- **같은 안내 메일이 두 번 나가지 않는다.** 안내 한 건은 DB의 한 행이고, 예약이면서 결과의 기록이다. 발송 함수는 그 행을 잠그고, 보내도 되는지 다시 확인하고, 보내고, 결과를 적는다. 같은 기록을 몇 번 집든, 동시에 집든 메일은 한 통이다. 이것은 실제 PostgreSQL에서 작업을 동시에 실행한 테스트로 확인한다.
- **예약은 큐가 아니라 DB에 있다.** 며칠 뒤의 작업을 큐에 넣어 두지 않는다. 신청을 저장하는 서비스가 같은 트랜잭션에서 예약을 맞추고, 정기 작업이 10분마다 "지금 보낼 기록"을 조회한다. Redis나 메일 서버가 멈춰 있어도 접수와 예약은 된다.
- **신청은 서비스와 조회 함수로만 읽고 쓴다.** 화면, API, 정기 작업, Sheets가 같은 함수를 거친다. 경로마다 규칙과 필터의 동작이 달라지지 않는다. 이 원칙은 구조 테스트가 확인한다.
- **신청은 개인정보다.** 삭제하면 그 자리에서 실제로 지운다. 로그와 오류 기록에는 이름, 이메일, 주소를 쓰지 않고 번호만 쓴다. 잡히지 않은 오류의 로그도 예외의 이름과 위치만 남긴다. 오류 화면은 문의 번호를 보여 주고, 그 번호로 로그를 찾는다.
- **계산할 수 있는 값은 저장하지 않는다.** 안내 메일의 상태("실패" 등)와 신청의 "미처리"는 조회할 때 계산한다. 상태를 바꿔 적는 작업에 기대면, 그 작업이 멈춘 날에 표시도 함께 틀린다.
- **신청은 모집 마감일에 잠긴다.** 연락 가능 날짜는 모집 마감 7일 전까지이고, 그 뒤 마감일까지가 담당자가 연락하고 처리를 마치는 여유다. 그래서 연락 가능 날짜가 지나도 마감일까지는 내용, 날짜, 상태를 고칠 수 있다. 완료가 아닌 채로 모집 마감일이 지나면 "미처리"로 보이고 내용과 상태를 고칠 수 없다. 삭제와 수동 안내는 할 수 있다. 완료된 신청도 마감일이 지나면 고칠 수 없다. 완료된 뒤에는 같은 이메일로 같은 교육에 다시 신청할 수 있다. 완료된 신청과 연락 가능 날짜까지 같으면 받지 않으므로 다른 날짜를 고른다.

## 테스트

호스트에서 돌린다. [uv](https://docs.astral.sh/uv/)와 Docker가 필요하다.

```bash
make setup-dev   # 의존성 설치, 커밋 전 훅
make db          # 테스트가 쓰는 PostgreSQL 컨테이너
make check       # 코드 검사, 문서와 테스트의 연결, 마이그레이션, import 규칙, 전체 테스트
```

- 테스트는 실제 PostgreSQL에서 돈다. 메일은 테스트용 메일함으로, Sheets는 가짜 클라이언트로 확인한다. 실제 메일과 실제 Google을 부르지 않는다.
- `uv run pytest`를 직접 부르면 설정이 뜨지 않는다. `make test`가 필요한 환경변수를 넘긴다. 일부만 돌리려면 `make test TEST_ARGS=tests/portal`처럼 쓴다.
- CI(GitHub Actions)가 같은 `make check`를 실행하고, 운영 이미지를 만들어 그 안에서 설정을 한 번 읽어 본다.

### 장애 시나리오

Redis, 워커, 스케줄러, 메일 서버가 멈췄다가 돌아올 때의 동작은 자동 테스트로 볼 수 없어 컨테이너를 실제로 내리고 올려서 본다.

```bash
make outage-check   # 한 시간쯤 걸린다
```

- 열두 가지 시나리오를 네 묶음으로 함께 돌린다. 무엇을 내리고 무엇을 확인하는지는 [docs/verification.md](docs/verification.md)의 "장애 시나리오"에 있다.
- 평소 쓰는 컨테이너와 섞이지 않게 별도의 한 벌을 다른 포트(181xx~183xx)로 띄우고, 끝나면 볼륨까지 지운다. 컨테이너가 28개쯤 더 뜬다.
- 메일은 Mailpit으로만 보낸다. `.env`에 실제 메일 서버가 적혀 있어도 값을 덮어쓰고, 컨테이너 안의 설정이 Mailpit이 아니면 시작하지 않는다.
- 실행한 결과는 검증 기록에 커밋과 함께 적는다.

## 만들지 않은 것과 알려진 한계

전체 목록은 [LIMITATIONS.md](LIMITATIONS.md)에 있다. 먼저 알아 둘 것만 옮긴다.

- **실제 AWS 배포, 회원가입, 교육을 등록하는 화면, CAPTCHA는 만들지 않았다.** 과제의 범위와 "비밀값 없이 실행된다"는 조건에 맞췄다.
- **드물게 같은 메일이 한 번 더 나갈 수 있다.** 메일 서버가 받은 직후, 결과를 적기 전에 워커가 멈춘 경우다. 빠뜨리는 것보다 한 번 더 보내는 쪽을 택했다.
- **"발송 완료"는 메일 서버가 받았다는 뜻이다.** 반송과 스팸 신고는 알지 못한다.
- **발송 작업이 멈춘 것은 당일에는 화면에 드러나지 않는다.** 그날은 "예정"으로 남고 다음 날 "실패"로 보인다.
- **모집 마감일이 지난 신청은 고칠 수 없다.** 잘못 완료로 바꾼 것을 마감 뒤에 알아차리면 되돌릴 길이 없다.
- **요청 수 제한은 Gunicorn 워커마다 따로 센다.** 실제 상한은 설정값의 1배에서 2배 사이다.
- **실제 휴대 기기, 화면 낭독기, Firefox에서는 확인하지 못했다.**

## 문서

| 문서 | 내용 |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | 구조와 흐름의 그림: 아키텍처, 서비스 흐름, ERD, 상태 |
| [INTEGRATIONS.md](INTEGRATIONS.md) | Google Sheets 내보내기와 실제 메일 발송을 켜는 방법 |
| [LIMITATIONS.md](LIMITATIONS.md) | 만들지 않은 것과 알려진 한계 |
| [docs/spec.md](docs/spec.md) | 사용자가 할 수 있는 일, 업무 규칙, API |
| [docs/plan.md](docs/plan.md) | 구조, 모델, 단계, 하네스 |
| [docs/verification.md](docs/verification.md) | 규칙과 테스트의 연결, 검증 기록 |
| [docs/aws.md](docs/aws.md) | AWS 사용 계획 |
| [docs/ai-usage.md](docs/ai-usage.md) | AI 도구를 쓴 방식과 검증 |
| [AGENTS.md](AGENTS.md) | 작업 원칙과 명령 |

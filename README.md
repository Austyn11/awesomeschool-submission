# 교육 신청 관리

## 프로젝트 개요

교육 기관이 교육을 소개하고, 신청을 받고, 받은 신청을 관리하는 Django 서비스.  
신청자는 로그인 없이 포털에서 교육을 보고 신청한다.  
담당자는 관리자 화면에서 신청을 조회, 수정, 삭제하고, 연락 가능 날짜의 안내 메일을 보내고, 목록을 Google Sheets로 내보낸다.   
과제의 필수 항목 4개와 우대 항목 4개를 구현했다.

## 실행 방법

Docker만 있으면 된다. 비밀값이나 설정 파일 없이 실행된다.

```bash
docker compose up --build -d --wait
```

처음에는 이미지를 만드느라 1~2분 걸린다. 명령이 끝나면 아래 주소가 열린다. 샘플 데이터(교육 8개, 신청 21건, 담당자 계정 1개)는 처음 띄울 때 자동으로 들어간다.

| 주소 | 내용 |
|---|---|
| http://localhost:8000/ | 포털(교육 목록, 교육 소개와 신청 폼) |
| http://localhost:8000/manage/ | 관리자 화면. 데모 계정 이메일: kim.manager@example.com 비밀번호: demo-password-2026 |
| http://localhost:8000/api/docs/ | API 문서. 스크립트를 외부(CDN)에서 받으므로 인터넷이 필요하다 |
| http://localhost:8025/ | Mailpit. 서비스가 보낸 메일이 여기에 쌓이고 실제로는 나가지 않는다 |


### 필요할 때만

| 하려는 일 | 방법 |
|---|---|
| 내린다 | `docker compose down` |
| 데이터까지 지우고 내린다 | `docker compose down -v` |
| 로그를 본다 | `docker compose logs -f web worker` |
| 포트가 겹친다 | `.env.example`을 `.env`로 복사해 `WEB_PORT`(기본 8000), `MAILPIT_PORT`(8025), `POSTGRES_PORT`(54329)를 바꾼다 |
| 며칠 뒤에 다시 본다 | `docker compose down -v`로 지우고 다시 띄운다. 샘플 데이터의 날짜는 처음 띄운 날을 기준으로 만들어져서, 며칠이 지나면 "오늘이 연락 가능 날짜인 신청"이 과거가 된다 |
| 실제 메일을 보내거나 Google Sheets 내보내기를 켠다 | 계정이 필요하다. [INTEGRATIONS.md](INTEGRATIONS.md)를 따른다. 켜지 않아도 나머지 기능은 모두 동작한다 |


## 사용 기술

| 영역 | 선택 |
|---|---|
| 언어, 프레임워크 | Python 3.13, Django 5.2 LTS, Django REST Framework, drf-spectacular |
| DB | PostgreSQL 17 |
| 작업 큐 | Celery, Redis |
| 웹 서버 | Nginx, Gunicorn |
| 화면 | Django 템플릿, 순수 JavaScript, CSS |
| 외부 연동 | Google Sheets(gspread, google-auth) |
| 실행 환경 | Docker Compose |
| 테스트와 검사 | pytest, ruff, import-linter, GitHub Actions |

## 설계 의도

규칙의 원문은 [docs/spec.md](docs/spec.md), 구조는 [docs/plan.md](docs/plan.md), 규칙과 테스트의 연결은 [docs/verification.md](docs/verification.md)에 있다.   
데이터 모델(ERD), 신청 처리 상태, 안내 메일 발송 상태의 그림은 [ARCHITECTURE.md](ARCHITECTURE.md)에 있다.

...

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

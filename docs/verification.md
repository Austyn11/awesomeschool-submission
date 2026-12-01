# 검증

규칙이 제대로 구현됐음을 어떻게 확인하는지의 기준 문서다.

## 규칙 식별자와 테스트

아래 표의 "테스트" 열은 그 규칙을 확인하는 테스트 파일이다. 테스트 폴더는 앱을 따르고(`tests/applications/`, `tests/portal/` 등), 테스트 이름이 규칙 식별자로 시작한다(예: `test_app01_...`). `make harness-check`가 이 표와 테스트의 연결을 확인한다.

테스트 파일의 이름은 그 테스트가 저장소에 들어올 때 적는다. 아직 테스트가 없는 규칙은 맡은 단계만 적혀 있다. 파일 이름 뒤에 갈래가 남아 있으면 그 갈래가 확인할 부분(API, 화면, 발송)이 더 있다는 뜻이다.

| 식별자 | 규칙 | 테스트 |
|---|---|---|
| AUTH-01 | 관리자 화면과 관리 API는 로그인한 활성 담당자만 쓴다 | `test_access`, `test_pages`, `test_manage_api` |
| AUTH-02 | 로그인 실패는 사유를 구분하지 않고 같은 문구로 거절한다 | `test_login` |
| AUTH-03 | 한 IP에서 10분 안에 로그인 실패가 10번이면 그 뒤의 시도를 비밀번호 검사 없이 거절한다. 성공한 로그인은 세지 않고, 세던 값을 지우지도 않는다 | `test_login` |
| COURSE-01 | 공개된 교육만 포털과 공개 API에 보인다 | `test_course_api`, `test_pages` |
| APP-01 | 같은 교육에 같은 이메일로 진행 중인 신청(완료도 종료도 아닌 것)은 하나다. 완료됐거나 종료됐으면 다시 신청할 수 있다. 같은 신청이 동시에 두 번 들어와도 하나만 접수된다 | `test_application_model`, `test_create_application`, `test_update_application`, `test_application_api`, `test_manage_api` |
| APP-02 | 연락 가능 날짜는 내일 이후만 받는다. 수정할 때는 바뀐 경우만 검사한다(완료된 신청의 지난 날짜는 다시 묻지 않는다) | `test_create_application`, `test_update_application`, `test_application_api`, `test_pages` |
| APP-03 | 공개되지 않았거나 마감된 교육은 신청을 받지 않는다 | `test_course_model`, `test_create_application`, `test_application_api` |
| APP-04 | 상태 변경은 이력을 남긴다. 같은 상태가 실린 수정은 이력을 만들지 않는다 | `test_update_application` |
| APP-05 | 동시에 상태를 바꿔도 이력의 이전 상태가 실제와 맞는다 | `test_update_application` |
| APP-06 | 공개 신청 API는 요청 수 제한을 넘으면 접수하지 않는다 | `test_application_api` |
| APP-07 | 이메일은 영문 주소만 받는다. 접수와 수정이 같다 | `test_application_api`, `test_manage_api` |
| APP-08 | 이름에 줄바꿈, 제어 문자, 인터넷 주소를 받지 않는다. 접수와 수정이 같다 | `test_application_api`, `test_manage_api` |
| APP-09 | 연락 가능 날짜는 접수일부터 90일까지 받는다. 수정할 때도 접수일부터 센다 | `test_create_application`, `test_update_application`, `test_application_api` |
| APP-10 | 완료되지 않은 채 연락 가능 날짜가 지난 신청은 종료다. 종료된 신청은 고칠 수 없고, 고친 결과가 종료가 되는 요청도 받지 않는다. 삭제와 수동 안내는 된다. 목록의 상태 조건과 화면, 내보내기의 상태는 종료를 따로 보여 준다 | `test_application_model`, `test_update_application`, `test_selectors`, `test_manage_api`, `test_pages`, `test_rows` |
| MAIL-01 | 자동 안내는 신청과 날짜마다 하나다. 같은 안내를 두 번 보내지 않는다(순차, 동시) | `test_contact_notice_model`, `test_send_contact_notice` |
| MAIL-02 | 접수는 신청과 안내 예약을 한 트랜잭션으로 저장하고, 큐나 메일 서버에 기대지 않는다 | `test_create_application` |
| MAIL-03 | 예약은 신청의 지금 상태를 따른다. 완료는 취소, 날짜 변경은 이동, 완료에서 되돌리면 되살리되 당일에 되돌린 신청은 예약하지 않는다. 날짜마다 한 번이다. 대기 중인 수동 요청은 바뀐 날짜로 따라간다 | `test_create_application`, `test_notice_sync` |
| MAIL-04 | 발송 직전에 기록과 신청을 다시 확인한다 | `test_send_contact_notice` |
| MAIL-05 | 자동 안내는 기준 날짜 당일 08시부터 보내고 날짜가 지나면 보내지 않는다. 수동 요청은 바로 보낸다. 자동은 세 번, 수동은 한 번 시도하고 실패로 표시한다. 실패한 시도 뒤 5분 안에는 다시 시도하지 않고, 쌓인 정기 작업은 버린다 | `test_due_notices`, `test_send_contact_notice`, `test_tasks`, `test_schedule` |
| MAIL-06 | 안내의 상태가 한 값으로 드러난다. 대기 기록이 날짜를 넘겼든 기록이 아예 없든 미발송이고, 목록의 필터는 그 값과 정확히 같다. 실패는 받는 주소의 문제와 그 밖을 나눈다 | `test_notice_state`, `test_manage_api`, `test_pages` |
| MAIL-07 | 수동 발송은 누른 사람을 기록하고, 보내는 중이거나 하루 한도를 넘으면 거부하며, 이미 보낸 신청은 확인을 거친다. 여러 건 발송은 미발송과 실패만 받는다. 수동 요청은 그 날짜의 자동 예약을 취소하고, 그 날짜는 다시 자동으로 예약하지 않는다. 요청은 저장이 확정된 뒤 바로 큐에 넣고, 넣지 못해도 성공한다 | `test_manual_notice`, `test_manage_api`, `test_tasks` |
| DATA-01 | 삭제는 신청과 그 상태 이력, 안내 기록을 실제로 지운다. 지운 신청은 조회, 수정, 안내 발송에서 없는 데이터이고, 같은 이메일로 다시 신청할 수 있다 | `test_delete_application`, `test_selectors`, `test_manual_notice`, `test_manage_api`, `test_pages` |
| DATA-02 | 로그와 오류 기록에 신청자의 이름, 이메일, 주소가 없다. 잡히지 않은 오류의 로그도 같다 | `test_delete_application`, `test_manual_notice`, `test_log_privacy`, `test_send_contact_notice`, `test_unhandled_errors`, `test_compose` |
| EXPORT-01 | 내보내기는 지금 페이지가 아니라 필터 결과 전체를 담는다 | `test_csv`, `test_export_service` |
| EXPORT-02 | 사용자 입력이 수식으로 실행되지 않는다. CSV는 값 앞에 작은따옴표를 붙이고, Sheets는 값을 문자열 값으로만 쓴다 | `test_rows`, `test_csv`, `test_export_service` |
| EXPORT-03 | 진행 중인 Sheets 내보내기는 하나다. 멈춘 채 남은 기록은 다음 요청이 실패로 바꾼다 | `test_export_job_model`, `test_export_service`, `test_api` |
| EXPORT-04 | Sheets는 2,000행을 넘으면 쓰지 않는다. Google을 부르기 전에, 쓸 행을 읽은 그 결과로 확인한다 | `test_export_service`, `test_api` |
| EXPORT-05 | Sheets 설정이 없으면 요청을 거절하고, 나머지 기능은 동작한다 | `test_export_service`, `test_api`, `test_panel` |
| OPS-01 | 정기 작업의 실행이 기록되고, 마지막 성공 기록이 오래되면 이상으로 본다. 기록에 개인정보가 없다 | 통합 |
| OPS-02 | 스케줄에 적힌 작업 이름마다 등록된 작업이 있다 | `test_schedule` |

## 무엇이 무엇을 확인하는가

| 구분 | 확인하는 것 | 방법 |
|---|---|---|
| 제품 테스트 | 업무 규칙, 잠금과 동시 실행, 응답의 형태 | `tests/`의 pytest. 실제 PostgreSQL에서 실행한다 |
| 실제 실행 확인 | 설정, 초기화 순서, 큐 연결, 실제 메일 전송, 실제 Sheets 연동 | 컨테이너를 띄워 직접 요청한다. 통합 담당이 하고 아래 검증 기록에 남긴다 |
| 하네스 검사 | 담당 경로, 문서와 테스트의 연결, 훅의 동작, 층의 순서 | `tests/harness/`. 위반을 일부러 넣어 검사가 실패하는지 본다 |

메일의 중복 방지는 훅이나 문자열 검색으로 판정하지 않는다. 실제 PostgreSQL에서 요청과 작업을 실행한 결과로 확인한다. 구조 테스트 같은 정적 검사는 보조 수단이다.

하네스 검사가 잡는 것:

| 일부러 넣는 위반 | 기대 결과 |
|---|---|
| 갈래가 공통 모델 파일을 고침 | 편집 전 훅, 커밋 전 훅, 담당 경로 검사가 모두 실패 |
| 남의 파일을 자기 폴더로 옮기거나 삭제 | 담당 경로 검사 실패(이전 경로도 본다) |
| 테스트 이름이 표에 없는 규칙 식별자를 가리킴 | `make harness-check` 실패 |
| 표가 없는 테스트 파일을 가리킴 | `make harness-check` 실패 |
| 표가 가리키는 파일에 그 규칙의 이름으로 시작하는 테스트가 없음(테스트를 지우거나 이름을 바꿈) | `make harness-check` 실패 |
| `.env`나 비밀 키로 보이는 내용을 커밋에 올림 | 커밋 전 훅 실패 |
| `main`에 직접 커밋 | 커밋 전 훅 실패 |
| 커밋 전 훅을 건너뛰는 커밋, 강제 푸시 | 명령 실행 전 훅이 막음 |
| CI가 실패했거나 끝나지 않은 풀 리퀘스트, `main`보다 뒤처진 브랜치를 합치려 함 | `make merge`가 거절. `gh pr merge`의 직접 호출은 명령 실행 전 훅이 막음 |
| 훅 없이 같은 위반을 풀 리퀘스트에 넣음 | CI의 담당 경로 검사 실패 |

## 확인의 종류

같은 "확인했다"라도 무게가 다르다. 보고와 아래 기록에서 섞어 쓰지 않는다.

| 종류 | 예 |
|---|---|
| 자동 테스트로 확인 | pytest가 통과했다 |
| 가짜 대상으로 확인 | 가짜 Sheets 클라이언트, 테스트용 메일함 |
| 실제로 실행해 확인 | 브라우저에서 화면을 봤다, 실제 스프레드시트에 썼다, 실제 워커가 메일을 보냈다 |
| 확인하지 못함 | 실행하지 못한 검사. 통과로 적지 않는다 |

## 검증 기록

검증 결과는 실행한 코드의 커밋과 함께 남긴다.

| 날짜 | 커밋 | 실행한 명령 | 결과 |
|---|---|---|---|
| 2026-11-29 | `804d2bd` | `make check` | 자동 테스트로 확인. 코드 검사, 문서 연결, 누락된 마이그레이션 없음, import 계약 유지, pytest 277개 통과 |
| 2026-11-29 | `804d2bd` | `make up` 뒤 `docker compose ps -a` | 실제로 실행해 확인. `init`이 0으로 끝난 뒤 `web`, `worker`, `scheduler`가 시작했고 일곱 개가 떠 있다. 처음에는 `worker`와 `scheduler`가 `packaging` 모듈이 없어 뜨지 않았다. 의존성에 더해 고쳤다 |
| 2026-11-29 | `804d2bd` | `curl http://localhost:8000/healthz`, 같은 요청에 `Host: unknown.example` | 실제로 실행해 확인. 둘 다 200. 같은 호스트로 `/`를 부르면 400 |
| 2026-11-29 | `804d2bd` | `curl -I http://localhost:8000/static/shared/api.js`, `/api/docs/` | 실제로 실행해 확인. 200이고 `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`가 한 번씩 있다 |
| 2026-11-29 | `804d2bd` | `curl http://localhost:8000/api/v1/manage/applications/` | 실제로 실행해 확인. 로그인하지 않은 요청은 403, 본문은 `code`와 `message` |
| 2026-11-29 | `804d2bd` | `docker compose exec web id -u` | 실제로 실행해 확인. 10001(루트가 아니다) |
| 2026-11-29 | `804d2bd` | `docker compose exec worker celery -A config inspect ping` | 실제로 실행해 확인. 워커 한 대가 응답한다 |
| 2026-11-29 | `804d2bd` | 19:00의 `docker compose logs scheduler worker` | 실제로 실행해 확인. 스케줄러가 두 작업을 10분 단위의 시각에 보낸다. 워커는 "등록되지 않은 작업"으로 기록한다. 작업은 C와 D 갈래가 만든다(`pending_tasks.txt`). 그 갈래를 합친 뒤 다시 본다 |
| 2026-11-29 | `804d2bd` | `docker compose stop redis` 뒤 `web`의 셸에서 `create_application(...)` | 실제로 실행해 확인. Redis가 내려가 있어도 신청과 대기 예약이 한 건씩 생기고 오류가 없다. 로그에는 신청 번호만 있다. 확인 뒤 지웠다. API를 거친 접수는 A 갈래를 합친 뒤 다시 본다 |
| 2026-11-29 | `804d2bd` | `make down` 뒤 `make up` | 실제로 실행해 확인. `init`이 다시 성공한다 |
| 2026-11-29 | `b1a3b68` | 풀 리퀘스트 1번의 CI(`check`) | 실제로 실행해 확인. 통과(57초) |
| 2026-11-29 | `b1a3b68` | 브라우저에서 화면 보기, 실제 메일 전송, 실제 Sheets 연동, 갈래 브랜치의 CI 담당 경로 검사 | 확인하지 못함. 화면, 발송 작업, 내보내기가 아직 없다. 담당 경로 검사는 갈래의 첫 풀 리퀘스트에서 본다 |
| 2026-11-29 | `ce53fe5` | 독립 검토(구현하지 않은 검토자가 `main...feat/foundation` 전체를 spec과 대조) | Critical 없음. Important 둘(발송 중의 수동 요청이 확인 없이 통과, 대기 중인 수동 요청이 자동 예약을 막는지의 테스트 없음)을 테스트부터 써서 고쳤다. 남긴 지적은 `docs/plans/0-foundation.md`의 "독립 검토에서 고치지 않고 남긴 것"에 있다 |
| 2026-11-29 | `651fa2d` | 풀 리퀘스트 2번의 CI(`check`) | 실제로 실행해 확인. 통과. 갈래 브랜치의 담당 경로 검사가 CI에서 처음 돌았고 통과했다 |
| 2026-11-30 | `27d4a0a` | `make scope-check TRACK=e BASE=c09684c` | 자동 테스트로 확인. 갈래 E가 바꾼 파일 10개가 모두 담당 경로 안에 있다 |
| 2026-11-30 | `27d4a0a` + `docker/init.sh`의 확인 제거 | `make up` 뒤 `docker compose logs init`, `web`의 셸에서 건수 세기 | 실제로 실행해 확인. `init`이 `seed_demo`를 실행하고 0으로 끝난다. 계정 2개, 교육 4개(공개 3개), 신청 20건. 신청의 세 상태와 안내의 여섯 상태가 모두 있다. 두 데모 계정으로 인증된다 |
| 2026-11-30 | 위와 같음 | `docker compose run --rm init`을 한 번 더 | 실제로 실행해 확인. 새로 만든 것이 0건이고 건수가 그대로다 |
| 2026-11-30 | 위와 같음 | `curl http://localhost:8000/media/courses/ai-literacy-basics.png` | 실제로 실행해 확인. 200, `image/png`. 샘플 이미지가 Nginx를 거쳐 나온다 |
| 2026-11-30 | 위와 같음 | 브라우저에서 샘플 데이터가 보이는 화면 | 확인하지 못함. 화면은 A와 B 갈래가 만든다. 그 갈래를 합칠 때 본다 |
| 2026-11-30 | `9702e6c`(A), `a726d43`(B), `bb6bc51`(C), `1cf7b93`(D) | 갈래마다 `make scope-check TRACK=<글자>`, `make check`, 풀 리퀘스트의 CI | 자동 테스트로 확인. 넷 다 통과. 전체 테스트는 A 349개, B 415개, C 360개, D 458개 |
| 2026-11-30 | 위와 같음 | 독립 검토(구현하지 않은 검토자 넷이 갈래마다 브랜치를 spec과 대조) | Critical 없음. Important 일곱. 공통 원인 셋(CSRF 실패의 문구, 조회 조건의 NUL, 내보내기의 시간 계산)은 풀 리퀘스트 9~11번으로, 나머지는 갈래가 고쳤다. 요청 수 제한은 구현을 두고 값과 문서를 맞췄다 |
| 2026-11-30 | `9702e6c` | `make up` 뒤 브라우저로 포털 | 실제로 실행해 확인. 목록과 소개(이미지 포함), 마감 안내, 입력란별 오류와 초점, 접수 완료 안내, 중복 신청의 문구, CSRF 실패의 문구, 375px에서 긴 제목이 넘치지 않음 |
| 2026-11-30 | `9702e6c` | 신청 접수 API에 215건을 연달아 요청 | 실제로 실행해 확인. 196건이 통과하고 19건이 429(`Retry-After` 있음). 워커 둘의 합계와 맞는다. `X-Forwarded-For`를 꾸며도 429다 |
| 2026-11-30 | `a726d43` | `make up` 뒤 브라우저로 관리자 화면 | 실제로 실행해 확인. 로그인, 목록과 필터, 상세. 다른 담당자가 상태를 바꾼 뒤 열려 있던 화면에서 주소만 저장하면 요청의 본문이 주소 하나이고 상태와 이력이 그대로다. `?q=%00`은 400과 입력란 옆의 문구 |
| 2026-11-30 | `bb6bc51` | `make up` 뒤 워커에서 `celery call applications.dispatch_contact_notices`, Mailpit의 API | 실제로 실행해 확인. 워커가 작업 둘을 등록했고, 오늘 보낼 안내 3건이 Mailpit에 3통으로 도착했다. 한 번 더 넘기고 관리 명령을 실행해도 3통 그대로다 |
| 2026-11-30 | `1cf7b93` | `make up` 뒤 CSV와 내보내기 API | 실제로 실행해 확인. CSV는 200, BOM, 9열, 필터 결과 전체. NUL과 잘못된 상태는 400. 설정이 없는 내보내기는 409 |
| 2026-11-30 | `31ec81a` | 풀 리퀘스트 7번의 CI | 실패(문서 테스트 `test_api_docs_are_generated_without_warnings` 1건, 635개 통과). 이 브랜치에 `main`의 `3c5185a`(열거형 이름 설정)가 없어서다. 통합 담당이 실패를 확인하지 않고 합쳤다. 절차의 위반이다. 합친 결과는 아래 두 줄로 확인했다 |
| 2026-11-30 | `3c5185a` + `31ec81a`(커밋 없이 겹침) | `make check` | 자동 테스트로 확인. 636개 통과 |
| 2026-11-30 | `998d425` | `make check`, `main`의 CI | 자동 테스트로 확인. 636개 통과, CI 통과. 네 갈래가 모두 합쳐진 상태다 |
| 2026-11-30 | `998d425` | `make up` 뒤 관리자 화면에서 "안내 보내기", 워커의 넘기기, Mailpit | 실제로 실행해 확인. 수동 요청이 대기 기록이 되고 자동 예약은 취소로 바뀌며, 넘기기 뒤 Mailpit에 도착하고 기록이 발송 완료가 된다. 목록 화면에 내보내기 조각이 끼워지고 CSV 주소가 목록의 조건을 따른다 |
| 2026-11-30 | `998d425` | 웹 서버, 워커, 스케줄러, Nginx의 로그에서 샘플 신청자의 이메일과 주소 찾기 | 실제로 실행해 확인. 없다 |
| 2026-11-30 | `998d425` | 실제 Google Sheets 쓰기 | 확인하지 못함. 서비스 계정 키와 시험용 시트가 없다. 인증과 연결을 직접 구성한 경로는 가짜 세션으로만 테스트했다 |
| 2026-11-30 | `998d425` | 실제 휴대 기기, 화면 낭독기, Safari와 Firefox의 확인 대화상자, 좁은 화면의 관리자 목록 | 확인하지 못함 |
| 2026-11-30 | `652f8f2` + 합치기 확인 | 열려 있는 풀 리퀘스트가 없는 번호와 이미 합쳐진 7번에 `python3 scripts/merge_pr.py` | 실제로 실행해 확인. 둘 다 합치지 않고 이유를 알린다 |
| 2026-12-01 | `266b797` | `make check` | 자동 테스트로 확인. 686개 통과 |
| 2026-12-01 | `266b797` | `make up` 뒤 공개 접수 API에 한글 도메인의 이메일, 인터넷 주소가 든 이름 | 실제로 실행해 확인. 둘 다 400이고 해당 입력란에 문구가 온다. 응답에 `X-Request-ID`가 있다. 신청 폼의 날짜 입력란에 `max`가 있다 |
| 2026-12-01 | `266b797` | DB 컨테이너에서 제약에 걸리는 UPDATE를 실행한 뒤 `docker compose logs db` | 실제로 실행해 확인. `ERROR` 한 줄(제약의 이름)만 남고 실패한 행(`DETAIL`)과 문장(`STATEMENT`)이 없다 |
| 2026-12-01 | `266b797` | 웹 컨테이너에서 같은 제약 위반을 일으켜 요청 오류 로거로 기록 | 실제로 실행해 확인. 예외의 이름, 제약의 이름, 파일과 줄만 찍히고 행의 값이 없다 |
| 2026-12-01 | `266b797` | 환경변수 없이 `docker compose config` | 실제로 실행해 확인. 이 컴퓨터에 여는 포트가 54329, 8000, 8025다 |
| 2026-12-01 | `266b797` | 워커(Celery)의 로그 형식 | 확인하지 못함. Celery가 로그 설정을 자기 형식으로 바꾼다. 작업 둘은 예외를 밖으로 내보내지 않아 문구가 찍힐 길이 없지만, 작업 밖에서 난 오류의 로그는 보지 않았다 |
| 2026-12-01 | `e2bb5b3` | `make merge PR=14` 뒤 `main`에서 `make check` | 자동 테스트로 확인. CI가 통과한 뒤 합쳤고 686개 통과 |
| 2026-12-01 | `eb4597c` | `make check` | 자동 테스트로 확인. 692개 통과 |
| 2026-12-01 | `eb4597c` | `make up` 뒤 미발송인 신청에 수동 발송을 요청하고 기록의 상태와 Mailpit을 본다 | 실제로 실행해 확인. 202가 오고 0.6초 뒤 기록이 발송 완료가 됐다. Mailpit의 메일이 한 통 늘었고 워커의 로그에는 번호만 있다 |
| 2026-12-01 | `eb4597c` | Redis를 멈춘 상태의 수동 발송 요청 | 자동 테스트로만 확인. 컨테이너에서는 해 보지 않았다 |

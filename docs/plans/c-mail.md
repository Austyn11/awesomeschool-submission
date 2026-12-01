# 갈래 C 상세 계획: 메일

> **뒤에 바뀐 것**: 이 계획을 쓴 뒤에 규칙과 화면이 여러 번 바뀌었다. 교육의 공개 여부, CSV 내려받기, 여러 건의 수동 발송, 수동 발송의 하루 한도, "오늘 발송 예정"이라는 안내 값은 지금의 코드에 없다. "종료"는 "미처리"로 이름이 바뀌었고, 그 기준은 연락 가능 날짜가 아니라 교육의 모집 마감일이다. 지금의 규칙은 `docs/spec.md`다.

브랜치 `track/c-mail`. 담당 경로는 `scripts/ownership/c.txt`다. 규칙의 원문은 `docs/spec.md` 8절의 "발송", "재시도와 실패", "날짜가 지난 안내"와 9절이다. 이 문서는 규칙을 다시 적지 않고 파일, 함수의 모양, 테스트 이름을 정한다.

## 0단계에서 받은 것

| 쓰는 것 | 모양 |
|---|---|
| 지금 보낼 기록 | `selectors.contact_notices_due_for_sending(*, now=None)`. 대기 상태의 수동 요청과, 기준 날짜가 오늘이고 08시가 지난 자동 안내. 번호 순이다 |
| 결과 적기 | `notice.record_success(now=None)`, `notice.record_failure(error_kind, now=None)`. 실패는 시도 횟수를 올리고, 한도(`notice.max_attempts()`: 자동 3, 수동 1)에 닿으면 실패로 바꾼다 |
| 설정 | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_TIMEOUT=10`, `DEFAULT_FROM_EMAIL`, `CONTACT_NOTICE_SEND_HOUR` |
| 스케줄 | `config/celery.py`가 `applications.dispatch_contact_notices`를 10분마다 부른다. 작업의 이름은 `applications/tasks.py`의 머리말에 있다 |
| 테스트 도구 | `queued_tasks`(큐 등록을 가로챈다), `run_concurrently`, `tests.factories.make_notice` |

0단계가 넘긴 약속 둘(`docs/plans/0-foundation.md`의 "C 갈래에 넘기는 약속")을 지킨다.

- 발송 함수는 안내 기록의 행을 잠그고 그 잠금을 결과를 적을 때까지 쥔다.
- 발송 함수는 신청 행을 잠그지 않는다.

## 정한 것

| 번호 | 결정 | 이유 |
|---|---|---|
| C1 | 잠금은 `select_for_update(skip_locked=True, of=("self",))`다. 신청과 교육을 `select_related`로 함께 읽되 잠그는 것은 기록의 행뿐이다 | 위의 약속. `of`를 빼면 함께 읽은 신청 행도 잠긴다 |
| C2 | 메일은 잠금을 쥔 트랜잭션 안에서 보낸다. 메일 서버 호출의 타임아웃은 `EMAIL_TIMEOUT`(10초)이다 | 잠금을 먼저 풀면 같은 기록을 다른 작업이 집는다. 타임아웃이 잠금의 길이를 묶는다 |
| C3 | 발송 함수는 예외를 밖으로 내보내지 않는다. 결과를 문자열 하나로 돌려준다: `sent`, `failed`, `retry`, `canceled`, `skipped`, `unrecorded`(보냈으나 결과를 적지 못했다. 독립 검토 뒤에 더했다) | spec 9절. 예외의 문구에는 받는 주소가 있을 수 있다 |
| C4 | 오류 종류는 `type(exc).__name__`이다 | spec 8절. `ADDRESS_ERROR_KINDS`가 이 이름으로 실패의 종류를 나눈다 |
| C5 | 정기 작업은 지금 보낼 기록의 번호마다 `send_contact_notice.apply_async(args=[번호], expires=600)`을 부르고 `{"queued": 건수}`를 돌려준다. 큐에 넣다 실패하면 거기서 멈추고 `{"queued": 넣은 건수, "error": 예외의 이름}`을 돌려준다 | 다음 실행(10분 뒤)이 다시 넣으므로 오래된 작업은 버린다. 기록은 대기로 남는다 |
| C6 | 관리 명령 `send_contact_notices`는 큐를 거치지 않고 지금 보낼 기록을 그 자리에서 한 건씩 보낸다. 결과별 건수를 출력한다 | 워커 없이도 같은 발송 함수로 보낼 수 있다(spec 8절 "Celery 작업과 관리 명령이 같은 함수를 쓴다") |
| C7 | 메일은 글자 본문과 HTML 본문을 함께 보낸다. 제목은 `[교육 제목] 교육 안내`다. 본문에 신청자의 이름, 교육 제목, 한 줄 소개를 쓴다. "오늘"이라는 말을 쓰지 않는다 | spec 8절 첫 문단 |
| C8 | `notifications.mail.send_mail`은 신청을 모른다. 받는 주소, 제목, 본문을 인자로 받는다 | 층의 순서. 도구는 아래에, 업무는 위에 둔다 |
| C9 | 로그에는 기록의 번호, 신청의 번호, 결과, 오류 종류만 쓴다 | `AGENTS.md`의 "개인정보" |

## 작업

### 1. 메일 한 통을 보내는 함수

- **파일**: `notifications/mail.py`
- **모양**: `send_mail(*, to: str, subject: str, text_body: str, html_body: str | None = None) -> None`. `EmailMultiAlternatives`로 한 통을 보낸다. 연결에 `timeout=settings.EMAIL_TIMEOUT`을 준다. 실패하면 예외를 그대로 올린다(잡는 것은 부르는 쪽이다).
- **테스트**: `tests/notifications/test_mail.py`
  - `test_send_mail_delivers_one_message_with_both_bodies`(`django.core.mail.outbox`)
  - `test_send_mail_uses_configured_timeout`
  - `test_send_mail_raises_on_failure`

### 2. 안내 한 건의 발송

- **파일**: `applications/mailing.py`, `templates/notifications/contact_notice.txt`, `templates/notifications/contact_notice.html`, `templates/notifications/contact_notice_subject.txt`
- **모양**: `send_contact_notice(notice_id: int, *, now: datetime | None = None) -> str`
  1. 트랜잭션을 열고 기록을 잠가 읽는다(C1). 없거나(지워진 신청) 다른 작업이 잡고 있으면 `skipped`.
  2. 발송 직전의 확인(spec 8절의 표).
     - 대기 상태가 아니면 `skipped`.
     - 자동이고 신청이 완료면 기록을 취소로 바꾸고 `canceled`.
     - 자동이고 기준 날짜가 신청의 지금 연락 가능 날짜가 아니거나 오늘이 아니면 그대로 두고 `skipped`.
  3. 그 순간의 신청에서 받는 주소와 내용을 읽어 `notifications.mail.send_mail`을 부른다.
  4. 성공이면 `record_success` → `sent`. 예외면 `record_failure(type(exc).__name__)` → 기록이 실패가 됐으면 `failed`, 아직 대기면 `retry`.
  - 오늘은 `timezone.localdate()`로 구한다(`now`가 오면 그 시각의 한국 날짜).
  - 수동 요청에는 2의 뒤 두 확인을 적용하지 않는다. 완료된 신청에도 보내고 날짜를 보지 않는다.
- **테스트**: `tests/notifications/test_send_contact_notice.py`
  - `test_mail01_running_twice_sends_one_mail`(순차)
  - `test_mail01_concurrent_runs_send_one_mail`(`run_concurrently`, `django_db(transaction=True)`. 한쪽은 `sent`, 다른 쪽은 `skipped`)
  - `test_mail04_non_pending_notice_is_left_alone`(발송 완료, 실패, 취소)
  - `test_mail04_auto_notice_of_completed_application_is_canceled`
  - `test_mail04_auto_notice_for_changed_date_is_left_pending`
  - `test_mail04_auto_notice_for_another_day_is_left_pending`
  - `test_mail04_manual_notice_ignores_status_and_date`
  - `test_mail05_auto_notice_fails_after_three_attempts`(두 번까지 `retry`와 대기, 세 번째에 `failed`)
  - `test_mail05_manual_notice_fails_after_one_attempt`
  - `test_data02_failure_stores_only_exception_name`(받는 주소가 든 문구의 예외를 던지게 하고 저장된 값과 로그를 본다)
  - `test_notice_of_deleted_application_ends_without_error`
  - `test_mail_uses_current_application_values`(이름과 이메일을 고친 뒤 보내면 고친 값으로 나간다)
  - `test_mail_text_has_course_and_name_and_no_today`
  - `test_send_does_not_lock_application_row`(발송 도중에 다른 연결이 신청을 고칠 수 있다)
  - `test_mail_server_timeout_is_recorded_as_failure`
- **도구**: `tests/notifications/conftest.py`에 오늘과 시각을 고정하는 픽스처, 메일 전송을 실패시키는 픽스처를 둔다.

### 3. 작업 둘

- **파일**: `applications/tasks.py`
- **모양**
  - `@shared_task(name="applications.send_contact_notice") send_contact_notice(notice_id)`: `mailing.send_contact_notice(notice_id)`의 결과를 돌려준다. Celery의 재시도를 쓰지 않는다. 다시 집는 것은 다음 정기 실행이다.
  - `@shared_task(name="applications.dispatch_contact_notices") dispatch_contact_notices()`(C5).
  - 인자는 번호뿐이다.
- **테스트**: `tests/notifications/test_tasks.py`
  - `test_mail05_dispatch_queues_today_auto_only_after_send_hour`(07:59와 08:00)
  - `test_mail05_dispatch_queues_manual_at_any_time`
  - `test_mail05_dispatch_skips_overdue_pending_and_leaves_status`
  - `test_dispatch_queues_ids_only`(`queued_tasks`의 인자가 번호 하나다)
  - `test_dispatch_twice_is_safe`(두 번 넣어도 메일은 한 통. 작업을 직접 실행해 확인한다)
  - `test_dispatch_returns_count_and_error_name_when_queue_fails`
  - `test_send_task_returns_result_without_raising`
- 끝나면 `tests/notifications/pending_tasks.txt`에서 `applications.dispatch_contact_notices`를 지운다. `tests/config/test_schedule.py`(OPS-02)가 그 이름의 작업이 등록됐는지 본다.

### 4. 관리 명령

- **파일**: `applications/management/__init__.py`, `applications/management/commands/__init__.py`, `applications/management/commands/send_contact_notices.py`
- **모양**: C6. 출력 예: `안내 발송: 보냄 3, 재시도 1, 실패 0, 취소 0, 건너뜀 0`.
- **테스트**: `tests/notifications/test_command.py`
  - `test_command_sends_due_notices_without_queue`
  - `test_command_twice_sends_each_mail_once`
  - `test_command_output_has_counts_only`(이름, 이메일, 주소가 출력에 없다)

## 다른 갈래와 만나는 곳

없다. B의 수동 발송 요청은 대기 기록을 만들 뿐이고, C는 그 기록을 조회 함수로 읽는다.

## 실제로 실행해 볼 것

갈래는 `make up`을 하지 않는다. 보고의 "확인하지 못함"에 적고 통합 담당이 합칠 때 본다: 워커가 작업 둘을 등록하는지, 샘플의 "오늘 발송 예정" 신청이 Mailpit에 도착하는지, 워커 로그에 개인정보가 없는지.

## 끝내는 조건

`make scope-check TRACK=c`, `make test TEST_ARGS=tests/notifications`, `make check`를 통과하고 `verify-handoff`의 형식으로 보고한다. 보고의 "문서에 반영할 것"에 MAIL-01, MAIL-04, MAIL-05, DATA-02의 테스트 파일을 적는다.

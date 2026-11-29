# 갈래 D 상세 계획: 내보내기

브랜치 `track/d-exports`. 담당 경로는 `scripts/ownership/d.txt`다. 규칙의 원문은 `docs/spec.md` 10절, 7절의 오류 표, 9절의 "멈춘 내보내기 처리", 5절의 "개인정보가 다른 곳에 남지 않게 하는 규칙"이다. 이 문서는 규칙을 다시 적지 않고 파일, 함수의 모양, 테스트 이름을 정한다.

## 0단계에서 받은 것

| 쓰는 것 | 모양 |
|---|---|
| 대상 조회 | `selectors.list_applications(filters)`. 쿼리 문자열의 값을 그대로 받는다. 신청마다 교육과 `notice_state_value`가 붙어 있다. 잘못된 값은 `ValidationFailed` |
| 문구 | `selectors.NOTICE_STATE_LABELS`, `application.get_status_display()` |
| 작업 기록 | `exports.models.ExportJob`(`Status`, `FILTER_KEYS`, `ACTIVE_STATUSES`, 진행 중인 작업을 하나로 묶는 부분 고유 제약). `save()`가 `FILTER_KEYS` 밖의 필터를 거절한다 |
| 예외 | `common.errors.ValidationFailed`, `Conflict(code, message, extra)`, `NON_FIELD` |
| 설정 | `GOOGLE_SHEETS_SPREADSHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_FILE`, `SHEETS_EXPORT_MAX_ROWS`, `EXPORT_STALE_MINUTES` |
| 스케줄 | `config/celery.py`가 `exports.fail_stale_jobs`를 10분마다 부른다 |
| 주소 | `config/urls.py`가 `export.csv`를 `ApplicationCsvExportView`에, `exports/urls.py`가 나머지 둘에 건다 |

## 정한 것

| 번호 | 결정 | 이유 |
|---|---|---|
| D1 | 열은 `COLUMNS` 하나로 정하고 CSV와 Sheets가 같은 `export_rows(queryset)`을 쓴다. 값은 모두 문자열이다. 접수 시각은 한국 시간의 `YYYY-MM-DD HH:MM` | spec 10절 "공통 함수" |
| D2 | 수식 방지: 값이 `=`, `+`, `-`, `@`, 탭, 줄바꿈 문자로 시작하면 앞에 작은따옴표(`'`)를 붙인다. `export_rows`에서 한 번 한다. Sheets는 여기에 더해 값을 문자열(`stringValue`)로 쓴다 | spec 10절. 탭과 줄바꿈은 같은 공격의 흔한 우회다 |
| D3 | CSV는 `StreamingHttpResponse`로 흘려보낸다. 쿼리셋은 `iterator()`로 읽는다. 앞에 UTF-8 BOM을 붙인다. 파일 이름은 `applications-YYYYMMDD.csv` | Excel이 한글을 깨뜨리지 않게 한다. 행 수 제한이 없으므로 메모리에 모으지 않는다 |
| D4 | CSV의 필터 값이 잘못되면 흘려보내기 전에 400을 낸다(쿼리셋을 만드는 시점에 `ValidationFailed`가 난다) | 응답을 시작한 뒤에는 상태 코드를 바꿀 수 없다 |
| D5 | 오류 코드: 설정 없음은 `sheets_not_configured`, 진행 중은 `export_in_progress`(부가 값 `job_id`) | spec 7절은 코드의 이름을 정하지 않았다 |
| D6 | 5,000행 초과는 요청 때 `ValidationFailed({NON_FIELD: [문구]})`(400), 실행 때 작업을 실패로 끝내고 `error_kind="too_many_rows"` | spec 7절과 10절 |
| D7 | `error_kind`의 값: `not_shared`(권한 없음), `not_found`(시트 없음), `too_many_rows`, `temporary`(일시 오류가 재시도 뒤에도 남음), `stale`(멈춘 작업), 그 밖은 예외의 이름. 화면의 문구는 `failure_message(error_kind)`가 정한다. 앞의 셋은 담당자가 할 일을, 나머지는 "잠시 뒤 다시 시도해 주세요"를 보여 준다 | spec 10절 "실패". 종류만 저장한다 |
| D8 | 요청의 서비스는 작업 기록을 만들기만 한다. 큐에 넣는 것은 API 뷰가 `transaction.on_commit` 뒤에 한다. 큐에 넣지 못해도 202로 답한다. 작업은 대기로 남고 정기 작업이 10분 뒤 실패로 바꾼다 | 서비스는 DB에 적기만 한다는 원칙을 내보내기에도 지킨다. 화면은 작업의 상태를 조회해 실패를 본다 |
| D9 | 진행 중인 작업의 판정은 사전 조회와 DB 제약 둘 다 한다. 제약에 걸린 `IntegrityError`는 세이브포인트 안에서 잡아 같은 409로 바꾼다 | 동시에 두 요청이 사전 조회를 함께 통과할 수 있다 |
| D10 | Sheets 클라이언트의 모양은 `replace_tab(spreadsheet_id, title, rows) -> str`(결과 주소) 하나다. 탭이 없으면 만들고, 지우기와 쓰기는 `batchUpdate` 한 번에 담는다(시트 전체 범위의 `updateCells`. 쓰지 않는 칸은 빈 값으로 덮인다). 가짜 클라이언트는 같은 모양이고 받은 호출을 기록한다 | spec 10절 "쓰는 방식". 탭을 만드는 요청은 따로여도 된다. 비는 순간이 없어야 하는 것은 지우기와 쓰기다 |
| D11 | 일시 오류(429, 500번대, 시간 초과)만 세 번까지 시도한다. 사이의 대기는 1초, 2초이고 대기 함수는 인자로 바꿀 수 있다 | spec 10절. 테스트가 실제로 기다리지 않는다 |
| D12 | Sheets의 대상은 `list_applications({작업의 필터, "ordering": "created_at"})`이다 | spec 10절 "정렬": 접수 순서로 고정 |
| D13 | 내보내기 조각은 템플릿 문맥의 `request`만 쓴다. 설정 여부는 조각이 자기 템플릿 태그(`exports/templatetags/exports_panel.py`의 `sheets_configured`)로 읽는다. 스크립트와 스타일은 조각이 스스로 싣는다 | B는 조각에 아무것도 넘기지 않는다(B의 계획). 두 갈래가 서로의 코드를 모른 채 만날 수 있다 |
| D14 | 조각의 폼은 교육과 상태를 목록의 지금 조건(`request.GET`)에서 읽어 숨은 값으로 싣고, 날짜 범위만 따로 받는다. 기간 버튼은 시작 날짜를 채운다. 시작 날짜의 처음 값은 목록에 날짜 조건이 있으면 그 값, 없으면 오늘의 3개월 전이다 | spec 10절 "기간과 행 수" |

## 작업

### 1. 열 구성과 수식 방지

- **파일**: `exports/services.py`
- **모양**
  - `COLUMNS = ("신청 번호", "교육", "이름", "이메일", "주소", "연락 가능 날짜", "상태", "안내", "접수 시각")`
  - `guard_formula(value: str) -> str`(D2)
  - `export_rows(queryset) -> Iterator[list[str]]`: 머리 행 없이 행만 낸다. "안내"는 `NOTICE_STATE_LABELS[application.notice_state_value]`.
- **테스트**: `tests/exports/test_rows.py`
  - `test_export02_values_starting_with_formula_characters_are_guarded`(`=`, `+`, `-`, `@`, 탭, 줄바꿈으로 시작하는 이름과 주소)
  - `test_export02_plain_values_are_unchanged`
  - `test_rows_have_nine_columns_in_documented_order`
  - `test_rows_use_notice_label_and_status_label`
  - `test_rows_use_seoul_time_for_created_at`

### 2. CSV 내려받기

- **파일**: `exports/csv.py`, `exports/api.py`
- **모양**
  - `stream_csv(queryset) -> Iterator[str]`: BOM, 머리 행, `export_rows`의 행을 `csv.writer`의 형식으로 낸다.
  - `ApplicationCsvExportView.get`: `list_applications(request.GET)`(D4) → `StreamingHttpResponse(stream_csv(...), content_type="text/csv; charset=utf-8")`, `Content-Disposition: attachment`.
- **테스트**: `tests/exports/test_csv.py`
  - `test_export01_csv_has_all_filtered_rows_not_one_page`(30건을 만들고 전부 나오는지)
  - `test_export01_csv_follows_list_filters_search_and_ordering`(`q`, `mail`, `ordering`까지)
  - `test_export02_csv_guards_formula_values`
  - `test_csv_quotes_commas_and_newlines`
  - `test_csv_starts_with_bom_and_header`
  - `test_csv_is_streamed_as_attachment`
  - `test_csv_with_bad_filter_is_400_before_streaming`
  - `test_csv_requires_staff`(로그인 없이 403)

### 3. Sheets 클라이언트

- **파일**: `exports/sheets.py`
- **모양**
  - 예외: `SheetsError(kind)`, `TemporarySheetsError(SheetsError)`. `kind`는 D7의 값이다.
  - `SheetsClient`: `replace_tab(spreadsheet_id, title, rows) -> str`(D10). `gspread`와 `google-auth`로 서비스 계정 인증을 한다. gspread의 `APIError`를 상태 코드에 따라 위의 예외로 바꾼다(403 → `not_shared`, 404 → `not_found`, 429와 500번대 → `TemporarySheetsError("temporary")`). 호출의 타임아웃을 정한다.
  - `FakeSheetsClient`: 같은 메서드. `calls`에 (스프레드시트, 탭, 행들)을 모으고, 정해 둔 예외를 순서대로 던질 수 있다.
  - `get_client() -> SheetsClient`: 설정으로 만든다. 테스트는 이 함수를 바꿔 끼운다.
  - `build_replace_request(sheet_id, rows) -> dict`: `batchUpdate`의 본문을 만드는 순수 함수. 네트워크 없이 테스트한다.
- **테스트**: `tests/exports/test_sheets.py`
  - `test_replace_request_clears_and_writes_in_one_request`(요청 하나에 시트 전체 범위가 들어 있다)
  - `test_replace_request_writes_values_as_strings`(`stringValue`만 있다)
  - `test_api_error_status_maps_to_kind`(403, 404, 429, 500)
  - `test_fake_client_records_calls`
- 실제 Google 호출은 테스트하지 않는다. 보고의 "확인하지 못함"에 적는다.

### 4. 요청과 실행의 서비스

- **파일**: `exports/services.py`
- **모양**
  - `sheets_configured() -> bool`: 스프레드시트 ID와 인증 키의 경로가 둘 다 있는가.
  - `request_sheets_export(*, actor, filters) -> ExportJob`: `filters`에서 `FILTER_KEYS`의 값만 남긴다 → 설정이 없으면 `Conflict("sheets_not_configured", ...)` → `list_applications(filters).count()`가 상한을 넘으면 D6 → 진행 중인 작업이 있으면 `Conflict("export_in_progress", ..., {"job_id": 번호})` → 작업을 만든다(D9).
  - `run_export_job(job_id, *, client=None, sleep=time.sleep) -> str`: 작업을 잠가 읽는다. 없거나 대기 상태가 아니면 `skipped`. 실행중으로 바꾸고 시작 시각을 적은 뒤 커밋한다. 대상을 조회한다(D12). 상한을 넘으면 D6. `client.replace_tab(...)`을 부른다(D11). 성공이면 행 수, 결과 주소, 완료 시각을 적고 `succeeded`. 실패면 `error_kind`와 완료 시각을 적고 `failed`. 예외를 밖으로 내보내지 않는다.
  - `fail_stale_jobs(*, now=None) -> int`: 대기나 실행중이고, 생성 시각과 시작 시각 중 늦은 쪽이 `EXPORT_STALE_MINUTES`보다 오래된 작업을 실패(`error_kind="stale"`)로 바꾼다. 바꾼 건수를 돌려준다.
  - `failure_message(error_kind) -> str`(D7).
- **테스트**: `tests/exports/test_export_service.py`
  - `test_export01_sheets_gets_all_filtered_rows_in_created_order`
  - `test_export03_second_request_is_409_with_job_id`
  - `test_export03_concurrent_requests_create_one_job`(`run_concurrently`, `django_db(transaction=True)`)
  - `test_export03_new_request_passes_after_previous_finished`
  - `test_export04_request_over_limit_is_rejected_without_job`(설정의 상한을 낮춘다)
  - `test_export04_run_over_limit_fails_without_writing`(요청 뒤에 신청이 늘어난 경우)
  - `test_export05_request_without_settings_is_409`
  - `test_request_stores_only_allowed_filter_keys`(`q`와 `mail`을 넘겨도 저장되지 않는다)
  - `test_request_with_bad_filter_is_400`
  - `test_run_marks_success_with_row_count_and_url`
  - `test_run_twice_writes_once`(두 번째는 `skipped`)
  - `test_run_retries_temporary_errors_up_to_three_times`
  - `test_run_does_not_retry_permanent_errors`
  - `test_run_stores_error_kind_only`
  - `test_run_of_missing_job_ends_without_error`
  - `test_stale_jobs_are_failed_by_later_of_created_and_started`(9분과 11분의 경계)
  - `test_stale_handler_twice_is_safe`
  - `test_failure_message_tells_what_staff_can_do`

### 5. 작업과 관리 명령

- **파일**: `exports/tasks.py`, `exports/management/__init__.py`, `exports/management/commands/__init__.py`, `exports/management/commands/fail_stale_exports.py`
- **모양**
  - `@shared_task(name="exports.run_export") run_export(job_id)`: `services.run_export_job(job_id)`의 결과를 돌려준다.
  - `@shared_task(name="exports.fail_stale_jobs") fail_stale_jobs()`: `{"failed": 건수}`.
  - 관리 명령 `fail_stale_exports`: 같은 서비스 함수를 부르고 건수를 출력한다.
- **테스트**: `tests/exports/test_tasks.py`
  - `test_run_export_task_takes_job_id_only`
  - `test_stale_task_returns_count`
  - `test_stale_command_prints_count`
- 끝나면 `tests/exports/pending_tasks.txt`에서 `exports.fail_stale_jobs`를 지운다.

### 6. API

- **파일**: `exports/serializers.py`, `exports/api.py`
- **모양**
  - `ExportRequestSerializer`: `course`, `status`, `contact_date_from`, `contact_date_to`. 모두 선택인 문자열이다. 값의 해석은 `list_applications`가 한다. 그 밖의 이름은 버린다.
  - `ExportJobSerializer`: `id`, `status`, `status_label`, `row_count`, `result_url`, `error_kind`, `message`(실패일 때 `failure_message`), `created_at`, `finished_at`.
  - `ExportJobCreateAPIView.post`: `request_sheets_export(actor=request.user, filters=검증된 값)` → `transaction.on_commit`에서 `run_export.delay(job.pk)`(D8) → 202와 작업의 표현.
  - `ExportJobDetailAPIView.get(pk)`: 작업의 표현. 없으면 404.
- **테스트**: `tests/exports/test_api.py`
  - `test_export_create_returns_202_and_queues_job_id`(`queued_tasks`)
  - `test_export03_create_while_active_is_409_with_job_id`
  - `test_export04_create_over_limit_is_400_with_guidance`
  - `test_export05_create_without_settings_is_409`
  - `test_export_create_still_202_when_queue_is_down`(큐 등록이 예외를 던지게 한다)
  - `test_export_detail_reports_status_and_failure_message`
  - `test_export_api_requires_staff`(두 주소 모두 403)
  - `test_export_api_does_not_accept_spreadsheet_id`(본문에 넣어도 서버의 값이 쓰인다)

### 7. 내보내기 조각

- **파일**: `templates/exports/_panel.html`, `exports/templatetags/__init__.py`, `exports/templatetags/exports_panel.py`, `static/exports/panel.js`, `static/exports/panel.css`
- **모양**
  - CSV: `export.csv`에 지금의 쿼리 문자열(`page` 제외)을 붙인 링크.
  - Sheets: D14의 폼, 기간 버튼 넷(최근 1개월, 3개월, 1년, 전체. 기본 3개월), 내보내기 버튼, 상태 자리. 버튼 옆에 "탭 전체가 교체됩니다"와 "고른 기간의 신청만 시트에 남습니다"를 적는다. 설정이 없으면 버튼이 `disabled`이고 이유를 적는다.
  - `panel.js`: 내보내기를 누르면 `api.request("POST", "/api/v1/exports/", 본문)`. 202면 2초마다 작업의 상태를 조회해 대기, 실행중, 완료, 실패를 보여 준다. 완료면 결과 링크를, 실패면 `message`를 보여 준다. 409 `export_in_progress`면 본문의 `job_id`를 이어서 조회한다. 그 밖의 오류는 `api.message`로 보여 준다.
- **테스트**: `tests/exports/test_panel.py`(조각을 직접 그려 본다)
  - `test_export05_panel_disables_sheets_button_without_settings`
  - `test_panel_enables_sheets_button_with_settings`
  - `test_panel_csv_link_keeps_current_filters_without_page`
  - `test_panel_defaults_start_date_to_three_months_ago`
  - `test_panel_warns_that_tab_is_replaced`

## 다른 갈래와 만나는 곳

- **B**: B의 목록 화면이 `{% include "exports/_panel.html" %}`로 조각을 끼운다. 넘겨받는 값은 없다(D13). D의 테스트는 조각을 `request`만 있는 문맥으로 직접 그린다. 관리자 화면 안에서의 모습은 합친 뒤에 본다.

## 실제로 실행해 볼 것

보고의 "확인하지 못함"에 적는다: 실제 스프레드시트에 쓰기(통합 단계), 관리자 화면 안에서 조각의 동작, 워커가 작업 둘을 등록하는지.

## 끝내는 조건

`make scope-check TRACK=d`, `make test TEST_ARGS=tests/exports`, `make check`를 통과하고 `verify-handoff`의 형식으로 보고한다. 보고의 "문서에 반영할 것"에 EXPORT-01~05의 테스트 파일을 적는다.

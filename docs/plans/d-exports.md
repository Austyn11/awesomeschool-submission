# 갈래 D 상세 계획: 내보내기

> **뒤에 바뀐 것**: CSV 내려받기는 구현했다가 뺐다. 과제가 요구한 내보내기는 Google Sheets이고, 내보내는 길을 하나만 두기로 했다. 아래에서 CSV를 다루는 곳(`exports/csv.py`, `ApplicationCsvExportView`, `export.csv` 주소, `test_csv`)은 지금의 코드에 없다. 지금의 규칙은 `docs/spec.md` 10절이다.

브랜치 `track/d-exports`. 담당 경로는 `scripts/ownership/d.txt`다. 규칙의 원문은 `docs/spec.md` 10절, 7절의 오류 표, 5절의 "개인정보가 다른 곳에 남지 않게 하는 규칙"이다. 이 문서는 규칙을 다시 적지 않고 파일, 함수의 모양, 테스트 이름을 정한다.

## 0단계에서 받은 것

| 쓰는 것 | 모양 |
|---|---|
| 대상 조회 | `selectors.list_applications(filters)`. 쿼리 문자열의 값을 그대로 받는다. 신청마다 교육과 `notice_state_value`가 붙어 있다. 잘못된 값은 `ValidationFailed` |
| 문구 | `selectors.NOTICE_STATE_LABELS`, `application.get_status_display()` |
| 내보내기 기록 | `exports.models.ExportJob`(`Status`, `FILTER_KEYS`, `ACTIVE_STATUSES`, 진행 중인 기록을 하나로 묶는 부분 고유 제약). `save()`가 `FILTER_KEYS` 밖의 필터를 거절한다. 상태의 "대기"는 쓰지 않는다. 기록은 실행중으로 만든다 |
| 예외 | `common.errors.ValidationFailed`, `Conflict(code, message, extra)`, `NON_FIELD` |
| 설정 | `GOOGLE_SHEETS_SPREADSHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_FILE`, `SHEETS_EXPORT_MAX_ROWS`, `EXPORT_STALE_MINUTES` |
| 테스트 도구 | `run_concurrently`(서로 다른 DB 연결로 동시 실행) |
| 주소 | `config/urls.py`가 `export.csv`를 `ApplicationCsvExportView`에, `exports/urls.py`가 나머지 둘에 건다 |

## 정한 것

| 번호 | 결정 | 이유 |
|---|---|---|
| D1 | 열은 `COLUMNS` 하나로 정하고 CSV와 Sheets가 같은 `export_rows(queryset)`을 쓴다. 값은 모두 문자열이다. 접수 시각은 한국 시간의 `YYYY-MM-DD HH:MM` | spec 10절 "공통 함수" |
| D2 | 수식 방지: 값이 `=`, `+`, `-`, `@`, 탭, 줄바꿈 문자로 시작하면 앞에 작은따옴표(`'`)를 붙인다. `export_rows`에서 한 번 한다. Sheets는 여기에 더해 값을 문자열(`stringValue`)로 쓴다 | spec 10절. 탭과 줄바꿈은 같은 공격의 흔한 우회다 |
| D3 | CSV는 `StreamingHttpResponse`로 흘려보낸다. 쿼리셋은 `iterator()`로 읽는다. 앞에 UTF-8 BOM을 붙인다. 파일 이름은 `applications-YYYYMMDD.csv` | Excel이 한글을 깨뜨리지 않게 한다. 행 수 제한이 없으므로 메모리에 모으지 않는다 |
| D4 | CSV의 필터 값이 잘못되면 흘려보내기 전에 400을 낸다(쿼리셋을 만드는 시점에 `ValidationFailed`가 난다) | 응답을 시작한 뒤에는 상태 코드를 바꿀 수 없다 |
| D5 | 오류 코드: 설정 없음은 `sheets_not_configured`, 진행 중은 `export_in_progress`(부가 값 `job_id`) | spec 7절은 코드의 이름을 정하지 않았다 |
| D6 | 2,000행 초과는 `ValidationFailed({NON_FIELD: [문구]})`(400)이다. Google을 부르기 전에 세고, 기록을 만들지 않는다 | spec 7절과 10절 |
| D7 | `error_kind`의 값: `not_shared`(권한 없음), `not_found`(시트 없음), `temporary`(일시 오류가 다시 시도한 뒤에도 남음), `stale`(멈춘 기록), 그 밖은 예외의 이름. 화면의 문구는 `failure_message(error_kind)`가 정한다. 앞의 둘은 담당자가 할 일을, 나머지는 "잠시 뒤 다시 시도해 주세요"를 보여 준다 | spec 10절 "실패". 종류만 저장한다 |
| D8 | 내보내기는 요청 안에서 실행한다. 기록을 실행중으로 만들어 커밋한 뒤 Google을 부르고, 끝나면 기록을 완료나 실패로 바꾼다. Google을 부르는 동안 DB 트랜잭션을 열어 두지 않는다. 응답은 201과 기록의 표현이고, 쓰기에 실패해도 201이며 기록의 상태가 실패다 | spec 10절 "연동". 기록을 먼저 커밋해야 다른 요청이 진행 중임을 보고(409), 도중에 서버가 멈춰도 흔적이 남는다 |
| D9 | 진행 중인 기록의 판정은 사전 조회와 DB 제약 둘 다 한다. 제약에 걸린 `IntegrityError`는 세이브포인트 안에서 잡아 같은 409로 바꾼다. 사전 조회에 앞서, 시작한 지 `EXPORT_STALE_MINUTES`(2분)가 지난 실행중 기록을 실패(`stale`)로 바꾼다 | 동시에 두 요청이 사전 조회를 함께 통과할 수 있다. 멈춘 기록의 정리를 정기 작업에 기대지 않는다(spec 10절 "동시 실행") |
| D10 | Sheets 클라이언트의 모양은 `replace_tab(spreadsheet_id, title, rows) -> str`(결과 주소) 하나다. 탭이 없으면 만들고, 지우기와 쓰기는 `batchUpdate` 한 번에 담는다(시트 전체 범위의 `updateCells`. 쓰지 않는 칸은 빈 값으로 덮인다). 가짜 클라이언트는 같은 모양이고 받은 호출을 기록한다 | spec 10절 "쓰는 방식". 탭을 만드는 요청은 따로여도 된다. 비는 순간이 없어야 하는 것은 지우기와 쓰기다 |
| D11 | Google 호출마다 타임아웃은 6초다. 일시 오류(429, 500번대, 시간 초과)는 내보내기 한 번에 한 번만 다시 시도한다. 사이의 대기는 1초이고 대기 함수는 인자로 바꿀 수 있다 | spec 10절. 가장 나쁜 경우(호출 넷과 대기 한 번)에도 25초쯤이라 Nginx의 제한 시간(35초) 안이다. 테스트가 실제로 기다리지 않는다 |
| D12 | Sheets의 대상은 `list_applications({요청의 필터, "ordering": "created_at"})`이다 | spec 10절 "정렬": 접수 순서로 고정 |
| D13 | 내보내기 조각은 템플릿 문맥의 `request`만 쓴다. 설정 여부는 조각이 자기 템플릿 태그(`exports/templatetags/exports_panel.py`의 `sheets_configured`)로 읽는다. 스크립트와 스타일은 조각이 스스로 싣는다 | B는 조각에 아무것도 넘기지 않는다(B의 계획). 두 갈래가 서로의 코드를 모른 채 만날 수 있다 |
| D14 | 조각의 폼은 교육과 상태를 목록의 지금 조건(`request.GET`)에서 읽어 숨은 값으로 싣고, 날짜 범위만 따로 받는다. 기간 버튼은 시작 날짜를 채운다. 시작 날짜의 처음 값은 목록에 날짜 조건이 있으면 그 값, 없으면 오늘의 3개월 전이다 | spec 10절 "기간과 행 수" |
| D15 | API 뷰의 메서드마다 `@extend_schema`로 요청, 성공 응답, 오류 응답(400, 403, 404, 409 가운데 나는 것)을 적는다. CSV는 조회 파라미터와 응답의 형식(`text/csv`)을 적는다. 설명(`summary`)은 한국어 한 줄이다 | `APIView`에는 `serializer_class`가 없어서 drf-spectacular가 요청과 응답을 추측하지 못한다. 적지 않으면 `/api/docs/`에 주소만 나온다. 공통 테스트(`tests/config/test_api_docs.py`)가 경고 없이 생성되는지 본다 |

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
  - `SheetsClient`: `replace_tab(spreadsheet_id, title, rows) -> str`(D10). `gspread`와 `google-auth`로 서비스 계정 인증을 한다. gspread의 `APIError`를 상태 코드에 따라 위의 예외로 바꾼다(403 → `not_shared`, 404 → `not_found`, 429와 500번대 → `TemporarySheetsError("temporary")`).
  - `FakeSheetsClient`: 같은 메서드. `calls`에 (스프레드시트, 탭, 행들)을 모으고, 정해 둔 예외를 순서대로 던질 수 있다.
  - `get_client() -> SheetsClient`: 설정으로 만든다. 호출의 타임아웃은 6초다(D11). 테스트는 이 함수를 바꿔 끼운다.
  - `build_replace_request(sheet_id, rows) -> dict`: `batchUpdate`의 본문을 만드는 순수 함수. 네트워크 없이 테스트한다.
- **테스트**: `tests/exports/test_sheets.py`
  - `test_replace_request_clears_and_writes_in_one_request`(요청 하나에 시트 전체 범위가 들어 있다)
  - `test_replace_request_writes_values_as_strings`(`stringValue`만 있다)
  - `test_api_error_status_maps_to_kind`(403, 404, 429, 500)
  - `test_fake_client_records_calls`
- 실제 Google 호출은 테스트하지 않는다. 보고의 "확인하지 못함"에 적는다.

### 4. 내보내기를 실행하는 서비스

- **파일**: `exports/services.py`
- **모양**
  - `sheets_configured() -> bool`: 스프레드시트 ID와 인증 키의 경로가 둘 다 있는가.
  - `export_to_sheets(*, actor, filters, client=None, sleep=time.sleep, now=None) -> ExportJob`
    1. `filters`에서 `FILTER_KEYS`의 값만 남긴다.
    2. 설정이 없으면 `Conflict("sheets_not_configured", ...)`.
    3. 대상을 조회한다(D12). 필터 값이 잘못되면 `ValidationFailed`. 건수가 상한을 넘으면 D6.
    4. 멈춘 기록을 실패로 바꾼다(D9). 실행중인 기록이 남아 있으면 `Conflict("export_in_progress", ..., {"job_id": 번호})`.
    5. 기록을 실행중으로 만들고 시작 시각을 적어 커밋한다(D8, D9).
    6. 행을 만들어 `client.replace_tab(...)`을 부른다(D11). 이 동안 트랜잭션을 열어 두지 않는다.
    7. 성공이면 행 수, 결과 주소, 완료 시각을 적고 상태를 완료로. 실패면 `error_kind`와 완료 시각을 적고 상태를 실패로. Google 쪽의 예외를 밖으로 내보내지 않는다.
    8. 6에서 예상하지 못한 예외가 나도 기록을 실패로 바꾼 뒤 끝낸다(`error_kind`는 예외의 이름). 실행중으로 남기지 않는다.
  - `failure_message(error_kind) -> str`(D7).
  - 로그에는 기록의 번호, 행 수, 결과, 오류 종류만 쓴다.
- **테스트**: `tests/exports/test_export_service.py`
  - `test_export01_sheets_gets_all_filtered_rows_in_created_order`
  - `test_export03_request_while_running_is_409_with_job_id`
  - `test_export03_concurrent_requests_run_one_export`(`run_concurrently`, `django_db(transaction=True)`. 가짜 클라이언트가 호출 안에서 잠시 멈춘다. 한쪽은 완료, 다른 쪽은 409)
  - `test_export03_new_request_passes_after_previous_finished`
  - `test_export03_stale_running_job_is_failed_by_next_request`(1분과 3분의 경계)
  - `test_export04_over_limit_is_rejected_without_job_or_call`(설정의 상한을 낮춘다. 기록이 없고 클라이언트가 불리지 않는다)
  - `test_export05_without_settings_is_409_without_job`
  - `test_export_stores_only_allowed_filter_keys`(`q`와 `mail`을 넘겨도 저장되지 않는다)
  - `test_export_with_bad_filter_is_400`
  - `test_export_marks_success_with_row_count_and_url`
  - `test_export_retries_temporary_error_once`
  - `test_export_does_not_retry_permanent_errors`
  - `test_export_failure_stores_error_kind_only`
  - `test_export_unexpected_error_does_not_leave_job_running`
  - `test_export_does_not_hold_transaction_during_call`(호출 도중에 다른 연결이 그 기록을 실행중으로 읽을 수 있다)
  - `test_failure_message_tells_what_staff_can_do`

### 5. API

- **파일**: `exports/serializers.py`, `exports/api.py`
- **모양**
  - `ExportRequestSerializer`: `course`, `status`, `contact_date_from`, `contact_date_to`. 모두 선택인 문자열이다. 값의 해석은 `list_applications`가 한다. 그 밖의 이름은 버린다.
  - `ExportJobSerializer`: `id`, `status`, `status_label`, `row_count`, `result_url`, `error_kind`, `message`(실패일 때 `failure_message`), `created_at`, `finished_at`.
  - `ExportJobCreateAPIView.post`: `export_to_sheets(actor=request.user, filters=검증된 값)` → 201과 기록의 표현. 이 뷰는 요청 전체를 트랜잭션으로 묶지 않는다.
  - `ExportJobDetailAPIView.get(pk)`: 기록의 표현. 없으면 404.
  - 문서(D15): 이 절의 두 뷰와 CSV 뷰. 오류 응답의 모양은 두 가지뿐이므로(spec 7절) 그 둘을 나타내는 시리얼라이저를 자기 파일에 두고 여러 뷰가 함께 쓴다.
- **테스트**: `tests/exports/test_api.py`
  - `test_export_create_returns_201_with_result_url`
  - `test_export_create_returns_201_with_failed_status_and_message`
  - `test_export03_create_while_running_is_409_with_job_id`
  - `test_export04_create_over_limit_is_400_with_guidance`
  - `test_export05_create_without_settings_is_409`
  - `test_export_create_does_not_use_queue`(`queued_tasks`가 비어 있다)
  - `test_export_detail_reports_status_and_failure_message`
  - `test_export_api_requires_staff`(두 주소 모두 403)
  - `test_export_api_does_not_accept_spreadsheet_id`(본문에 넣어도 서버의 값이 쓰인다)

### 6. 내보내기 조각

- **파일**: `templates/exports/_panel.html`, `exports/templatetags/__init__.py`, `exports/templatetags/exports_panel.py`, `static/exports/panel.js`, `static/exports/panel.css`
- **모양**
  - CSV: `export.csv`에 지금의 쿼리 문자열(`page` 제외)을 붙인 링크.
  - Sheets: D14의 폼, 기간 버튼 넷(최근 1개월, 3개월, 1년, 전체. 기본 3개월), 내보내기 버튼, 상태 자리. 버튼 옆에 "탭 전체가 교체됩니다"와 "고른 기간의 신청만 시트에 남습니다"를 적는다. 설정이 없으면 버튼이 `disabled`이고 이유를 적는다.
  - `panel.js`: 내보내기를 누르면 버튼을 끄고 "내보내는 중"을 보여 준 뒤 `api.request("POST", "/api/v1/exports/", 본문)`. 201이면 본문의 상태를 본다. 완료면 결과 링크와 행 수를, 실패면 `message`를 보여 준다. 그 밖의 오류(400, 409, 연결 실패)는 `api.message`로 보여 준다. 끝나면 버튼을 다시 켠다. 상태를 주기적으로 조회하지 않는다.
- **테스트**: `tests/exports/test_panel.py`(조각을 직접 그려 본다)
  - `test_export05_panel_disables_sheets_button_without_settings`
  - `test_panel_enables_sheets_button_with_settings`
  - `test_panel_csv_link_keeps_current_filters_without_page`
  - `test_panel_defaults_start_date_to_three_months_ago`
  - `test_panel_warns_that_tab_is_replaced`

## 다른 갈래와 만나는 곳

- **B**: B의 목록 화면이 `{% include "exports/_panel.html" %}`로 조각을 끼운다. 넘겨받는 값은 없다(D13). D의 테스트는 조각을 `request`만 있는 문맥으로 직접 그린다. 관리자 화면 안에서의 모습은 합친 뒤에 본다.

## 실제로 실행해 볼 것

보고의 "확인하지 못함"에 적는다: 실제 스프레드시트에 쓰기(통합 단계), 관리자 화면 안에서 조각의 동작, 실제 Google 호출이 걸리는 시간.

## 끝내는 조건

`make scope-check TRACK=d`, `make test TEST_ARGS=tests/exports`, `make check`를 통과하고 `verify-handoff`의 형식으로 보고한다. 보고의 "문서에 반영할 것"에 EXPORT-01~05의 테스트 파일을 적는다. `make check`에는 API 문서가 경고 없이 생성되는지 보는 테스트가 들어 있다. 요청과 응답을 적지 않은 뷰가 있으면 거기서 실패한다.

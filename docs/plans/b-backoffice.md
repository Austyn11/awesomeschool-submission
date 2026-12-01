# 갈래 B 상세 계획: 관리자 화면

> **뒤에 바뀐 것**: 이 계획을 쓴 뒤에 규칙과 화면이 여러 번 바뀌었다. 교육의 공개 여부, CSV 내려받기, 여러 건의 수동 발송, 수동 발송의 하루 한도, "오늘 발송 예정"이라는 안내 값은 지금의 코드에 없다. "종료"는 "미처리"로 이름이 바뀌었고, 그 기준은 연락 가능 날짜가 아니라 교육의 모집 마감일이다. 지금의 규칙은 `docs/spec.md`다.

브랜치 `track/b-backoffice`. 담당 경로는 `scripts/ownership/b.txt`다. 규칙의 원문은 `docs/spec.md` 3절, 5절, 6절의 관리자 화면과 "변경 뒤 목록의 일관성", 7절, 8절의 "안내의 상태"와 "수동 발송", "여러 건 수동 발송"이다. 이 문서는 규칙을 다시 적지 않고 파일, 함수의 모양, 테스트 이름을 정한다.

## 0단계에서 받은 것

| 쓰는 것 | 모양 |
|---|---|
| 목록 | `selectors.list_applications(filters)`. `request.GET`을 그대로 넘긴다. 모르는 키(`page` 포함)는 무시한다. 잘못된 값은 `ValidationFailed`. 신청마다 `notice_state_value`, `notice_error_kind`가 붙어 있다 |
| 한 건 | `selectors.get_application(id)`. 없으면 `Application.DoesNotExist`(404가 된다) |
| 상세의 기록 | `selectors.status_logs_of(application)`, `selectors.contact_notices_of(application)`. 최근 것이 먼저이고 담당자가 함께 온다 |
| 문구 | `selectors.NOTICE_STATE_LABELS`, `selectors.MAIL_FILTERS`, `selectors.ORDERING_CHOICES`, `models.failure_tone_of(error_kind)`, `models.FAILURE_TONE_LABELS`, `Application.Status` |
| 수정 | `services.update_application(*, application_id, actor, changes, note="")`. `changes`의 키는 `EDITABLE_FIELDS` 안이어야 한다(밖이면 `ValueError`) |
| 삭제 | `services.delete_application(*, application_id, actor)` |
| 수동 발송 | `services.request_manual_notice(*, application_id, actor, confirm_resend=False)`, `services.request_manual_notices(*, application_ids, actor)` → `ManualNoticesResult(requested, skipped)` |
| 접근 | 화면은 `accounts.access.StaffRequiredMixin`, API는 기본 권한이 `IsStaff`다. 로그인과 로그아웃의 주소(`login`, `logout`)는 이미 있다 |
| 화면의 바탕 | `templates/base.html`, `static/shared/base.css`, `static/shared/api.js` |

## 정한 것

| 번호 | 결정 | 이유 |
|---|---|---|
| B1 | 페이지 크기는 20이다. 범위를 벗어난 `page`는 화면과 API가 다르게 답한다. 화면은 마지막으로 유효한 페이지로 맞춘다(Django의 `Paginator.get_page`). API는 404(`not_found`)다. 숫자가 아닌 값도 같다 | 화면은 spec 6절의 요구다(삭제 뒤 페이지가 비면 마지막 유효한 페이지로 간다). 상태를 바꾼 행이 필터에서 빠질 때도 같은 일이 생긴다. API는 DRF의 기본 동작을 그대로 쓴다 |
| B2 | 목록 API의 페이지는 DRF의 `PageNumberPagination`을 쓴다(`page_size = 20`). 응답은 DRF의 표준 모양 `{"count", "next", "previous", "results": [...]}`이다. 페이지 크기를 바꾸는 파라미터는 받지 않는다. 결과가 0건이면 1페이지가 빈 목록으로 온다 | DRF를 아는 사람에게 익숙한 모양이고, 없는 페이지의 404가 기본 동작이라 따로 만들 코드가 없다 |
| B3 | 신청의 표현(목록의 행과 상세가 같다): `id`, `course`(`slug`, `title`), `name`, `email`, `address`, `contact_date`, `status`, `status_label`, `notice_state`, `notice_label`, `notice_failure_tone`(`address`, `error`, null), `created_at`, `updated_at`. 상세는 여기에 `status_logs`와 `contact_notices`를 더한다 | 화면의 "안내" 칸과 같은 값을 API도 준다. 값은 주석(`notice_state_value`)에서 읽는다. 다시 계산하지 않는다 |
| B4 | 수정(PATCH)의 본문: `name`, `email`, `address`, `contact_date`, `status`, `note` 가운데 온 것만. 모르는 이름이 오면 400(그 이름에 문구). 응답은 고친 뒤의 상세(B3) | `course`를 바꾸려는 요청을 조용히 무시하지 않는다. `update_application`은 모르는 키를 `ValueError`로 거절하므로 시리얼라이저에서 먼저 막는다 |
| B5 | 수동 발송의 본문은 `{"confirm_resend": 불리언}`(선택). 응답은 202와 `{"notice_state": "due_today", "notice_label": ...}` | 화면이 그 행의 "안내" 칸을 바로 고칠 수 있다 |
| B6 | 여러 건 발송의 본문은 `{"application_ids": [번호...]}`. 빈 목록은 400. 시리얼라이저가 목록의 길이를 1,000으로 제한한다. 100건의 업무 한도는 서비스가 본다. 응답은 202와 `{"requested", "skipped"}` | 0단계의 검토가 남긴 항목이다. 본문의 크기 제한은 형식이고 한도는 규칙이다 |
| B7 | 목록 영역의 조각은 같은 주소(`/manage/`)에 요청 헤더 `X-Partial: list`를 붙여 받는다. 뷰는 `backoffice/_application_list.html`만 그려 돌려준다. 조각에는 표, 건수, 페이지 이동이 모두 든다 | 주소의 쿼리 문자열이 필터 그대로다. 조각을 위한 파라미터를 더하지 않는다 |
| B8 | 목록 화면에서 필터 값이 잘못되면(`ValidationFailed`) 400으로 페이지를 그리되, 빈 목록과 파라미터별 오류 문구를 보여 준다 | 주소를 손으로 고친 경우다. 500이 아니어야 한다 |
| B9 | 삭제의 확인 창은 `<dialog>`다. "되돌릴 수 없습니다"를 적고, 확인을 눌러야 DELETE를 보낸다. 다시 보내기의 확인도 같은 방식이다(409 `notice_already_sent`를 받으면 묻고 `confirm_resend`를 참으로 다시 보낸다) | spec 5절의 "삭제", 8절의 "수동 발송" |
| B10 | 로그아웃은 CSRF 토큰을 담은 `<form method="post">`다 | spec 6절 |
| B11 | 이상 표시의 띠는 만들지 않는다. `templates/backoffice/base.html`에 빈 블록 `status_banner`만 둔다 | 띠는 통합 단계의 일이다(plan 6절) |
| B12 | API 뷰의 메서드마다 `@extend_schema`로 요청, 성공 응답, 오류 응답(400, 403, 404, 409 가운데 나는 것)을 적는다. 목록은 조회 파라미터(`course`, `status`, 날짜 범위, `q`, `ordering`, `mail`, `page`)도 적는다. 설명(`summary`)은 한국어 한 줄이다 | `APIView`에는 `serializer_class`가 없어서 drf-spectacular가 요청과 응답을 추측하지 못한다. 적지 않으면 `/api/docs/`에 주소만 나온다. 공통 테스트(`tests/config/test_api_docs.py`)가 경고 없이 생성되는지 본다 |
| B13 | 입력의 시리얼라이저는 일반 `Serializer`다. 출력의 시리얼라이저는 `ModelSerializer`를 써도 된다(읽기 전용) | 입력에 `ModelSerializer`를 쓰면 `.save()`가 서비스를 우회하고, 고유 제약의 검사가 자동으로 붙어 중복 규칙이 두 곳에 생긴다. 출력은 그런 문제가 없다 |

## 작업

### 1. 로그인 화면과 관리자 화면의 바탕

- **파일**: `templates/registration/login.html`, `templates/backoffice/base.html`, `static/backoffice/backoffice.css`
- **모양**: 로그인 폼은 `EmailAuthenticationForm`을 그린다. 실패 문구는 폼의 것을 그대로 보여 준다. 바탕에는 머리글(서비스 이름, 로그인한 담당자의 이름, 로그아웃 폼), `status_banner` 블록, `content` 블록이 있다.
- **테스트**: `tests/backoffice/test_pages.py`
  - `test_auth01_list_page_redirects_anonymous_to_login`
  - `test_auth01_detail_page_redirects_anonymous_to_login`
  - `test_auth01_deactivated_staff_is_sent_to_login`
  - `test_login_page_renders_and_logs_in`
  - `test_logout_is_post_form_with_csrf`

### 2. 담당자 전용 API: 목록과 상세

- **파일**: `applications/api/serializers_manage.py`, `applications/api/manage.py`
- **모양**
  - `ApplicationSerializer`(B3), `ApplicationDetailSerializer`(B3에 기록을 더함). `status_logs`의 항목: `from_status`, `to_status`, `changed_by`(이름), `note`, `created_at`. `contact_notices`의 항목: `kind`, `status`, `target_date`, `requested_by`(이름 또는 null), `attempts`, `sent_at`, `failure_tone`, `created_at`. 오류 종류의 원문(`error_kind`)은 내보내지 않는다.
  - `ApplicationListPagination(PageNumberPagination)`: `page_size = 20`. `applications/api/manage.py`에 둔다.
  - `ApplicationListAPIView.get`: `list_applications(request.GET)` → `ApplicationListPagination().paginate_queryset(...)`(없는 페이지는 `NotFound`가 되어 404다. B1) → `get_paginated_response(...)`(B2).
  - `ApplicationDetailAPIView.get(pk)`: `get_application(pk)`.
  - 문서(B12): 이 절과 다음 절의 뷰 전부. 오류 응답의 모양은 두 가지뿐이므로(spec 7절) 그 둘을 나타내는 시리얼라이저를 자기 파일에 두고 여러 뷰가 함께 쓴다.
- **테스트**: `tests/backoffice/test_manage_api.py`
  - `test_auth01_manage_api_rejects_anonymous_with_403`(네 주소와 메서드 전부)
  - `test_auth01_manage_api_rejects_deactivated_staff`
  - `test_list_api_filters_by_every_parameter`(spec 7절의 파라미터 표)
  - `test_list_api_rejects_bad_ordering_and_mail_with_400`
  - `test_list_api_pages_results_in_drf_shape`(`count`, `next`, `previous`, `results`. `next`의 주소가 필터를 유지한다)
  - `test_list_api_out_of_range_or_non_numeric_page_is_404`
  - `test_list_api_without_results_returns_empty_first_page`
  - `test_mail06_list_api_mail_filter_matches_notice_state`(안내의 값이 `missed`인 신청과 `mail=missed`의 결과가 같다)
  - `test_mail06_list_api_reports_failure_tone`
  - `test_detail_api_has_status_logs_and_notices`
  - `test_data01_detail_api_of_deleted_application_is_404`

### 3. 담당자 전용 API: 수정, 삭제, 수동 발송

- **파일**: 위와 같음
- **모양**
  - `ApplicationUpdateSerializer`(B4): 모든 입력란이 선택이다. 길이와 형식만 본다. `status`는 `Application.Status`의 값. 모르는 이름은 `validate`에서 `initial_data`와 비교해 거절한다.
  - `ApplicationDetailAPIView.patch(pk)`: 검증 → `note`를 떼어 내고 나머지를 `changes`로 → `update_application(...)` → `get_application(pk)`으로 다시 읽어 200.
  - `ApplicationDetailAPIView.delete(pk)`: `delete_application(...)` → 204.
  - `ApplicationNoticeAPIView.post(pk)`(B5), `ApplicationBulkNoticeAPIView.post`(B6).
- **테스트**: `tests/backoffice/test_manage_api.py`
  - `test_patch_updates_fields_and_returns_detail`
  - `test_patch_status_creates_log_with_actor_and_note`
  - `test_patch_rejects_unknown_field_such_as_course`
  - `test_patch_reports_service_errors_by_field`(중복 이메일, 오늘 이전의 날짜)
  - `test_data01_delete_returns_204_and_removes_row`
  - `test_data01_deleted_number_is_404_for_get_patch_delete_notice`
  - `test_mail07_notice_request_returns_202_and_records_actor`
  - `test_mail07_notice_request_conflicts_are_409_with_code`(`notice_pending`, `notice_already_sent`, `notice_limit`)
  - `test_mail07_confirm_resend_passes_already_sent`
  - `test_mail07_bulk_notice_returns_requested_and_skipped`
  - `test_mail07_bulk_notice_over_limit_is_400_on_application_ids`
  - `test_bulk_notice_rejects_empty_or_non_integer_ids`
  - `test_write_api_requires_csrf_token`(`Client(enforce_csrf_checks=True)`로 PATCH)

### 4. 신청 목록 화면

- **파일**: `backoffice/views.py`, `templates/backoffice/application_list.html`, `templates/backoffice/_application_list.html`, `static/backoffice/application-list.js`
- **모양**
  - `ApplicationListPageView.get`: `list_applications(request.GET)` → 페이지(B1). 헤더가 있으면 조각만(B7). 필터 폼의 선택지로 `Course`(공개 여부와 무관하게 전부), 상태, 안내 조건, 정렬을 넘긴다. 조회만 한다.
  - 필터 폼은 `method="get"`의 일반 폼이다. 페이지 이동과 정렬의 링크는 지금의 쿼리 문자열을 유지한다.
  - 행: 선택 체크박스, 번호(상세로 가는 링크), 교육, 이름, 이메일, 연락 가능 날짜, 상태(`<select>`), 안내(문구와 실패의 종류. 색과 글자를 함께 쓴다), 접수 시각.
  - `application-list.js`: 상태의 `<select>`가 바뀌면 PATCH를 보내고 목록 조각을 다시 받아 교체한다. 실패하면 `<select>`를 이전 값으로 되돌리고 오류를 보여 준다. 고른 행의 "안내 보내기"는 여러 건 발송을 부르고 결과(요청한 수, 건너뛴 수)를 보여 준 뒤 조각을 다시 받는다.
  - 내보내기 영역은 조각 밖에 `{% include "exports/_panel.html" %}`로 끼운다("다른 갈래와 만나는 곳").
- **테스트**: `tests/backoffice/test_pages.py`
  - `test_list_page_shows_rows_with_notice_labels`
  - `test_mail06_list_page_shows_failure_tone_as_text`
  - `test_list_page_keeps_filters_in_page_links`
  - `test_list_page_with_partial_header_returns_fragment_only`
  - `test_list_page_clamps_page_after_last_row_is_gone`
  - `test_list_page_with_bad_filter_shows_error_not_500`
  - `test_list_page_includes_export_panel`
  - `test_page_views_do_not_change_data`(POST는 405)

### 5. 신청 상세 화면

- **파일**: `backoffice/views.py`, `templates/backoffice/application_detail.html`, `static/backoffice/application-detail.js`
- **모양**
  - `ApplicationDetailPageView.get(pk)`: `get_application`, `status_logs_of`, `contact_notices_of`. 없으면 404.
  - 수정 폼(이름, 이메일, 주소, 연락 가능 날짜, 상태, 메모), 상태 이력의 표, 안내 기록의 표(구분, 누른 사람, 결과, 시각), "안내 보내기" 버튼, 삭제 버튼과 확인 창(B9).
  - `application-detail.js`: 저장은 PATCH. 성공하면 페이지를 다시 불러온다(이력과 안내의 값이 서버의 것과 같아야 한다). 실패하면 입력값을 그대로 두고 입력란 옆에 오류를 보여 준다. 삭제에 성공하면 목록으로 간다. 목록의 주소는 들어올 때의 쿼리 문자열을 `next`로 받아 유지한다(같은 사이트의 `/manage/`로 시작하는 값만 쓴다).
- **테스트**: `tests/backoffice/test_pages.py`
  - `test_detail_page_shows_fields_logs_and_notices`
  - `test_data01_detail_page_of_deleted_application_is_404`
  - `test_detail_page_has_delete_dialog_with_irreversible_warning`
  - `test_detail_page_ignores_external_next`
- **화면에서 볼 것**(보고의 "확인하지 못함"에 적는다): 상태를 바꾼 행이 필터에서 빠질 때의 갱신, 삭제 뒤의 페이지 이동, 실패했을 때 기존 값이 남는지, 확인 창.

## 다른 갈래와 만나는 곳

- **D**: 목록 화면이 `templates/exports/_panel.html`을 끼운다. B는 조각에 아무것도 넘기지 않는다. 조각은 템플릿 문맥의 `request`만 쓰고, 자기 스크립트와 스타일을 스스로 싣는다. D가 합쳐지기 전에는 빈 조각이다. B의 테스트는 조각이 끼워졌는지(템플릿이 쓰였는지)만 본다.
- **C**: 없다. 수동 발송은 대기 기록을 만들 뿐이고, 보내는 것은 C의 작업이다.

## 끝내는 조건

`make scope-check TRACK=b`, `make test TEST_ARGS=tests/backoffice`, `make check`를 통과하고 `verify-handoff`의 형식으로 보고한다. 보고의 "문서에 반영할 것"에 AUTH-01, MAIL-06, MAIL-07, DATA-01의 테스트 파일을 적는다. `make check`에는 API 문서가 경고 없이 생성되는지 보는 테스트가 들어 있다. 요청과 응답을 적지 않은 뷰가 있으면 거기서 실패한다.

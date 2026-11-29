# 갈래 A 상세 계획: 포털

브랜치 `track/a-portal`. 담당 경로는 `scripts/ownership/a.txt`다. 규칙의 원문은 `docs/spec.md` 4절, 5절의 "기본"과 "자동 제출 줄이기", 6절의 포털, 7절이다. 이 문서는 규칙을 다시 적지 않고 파일, 함수의 모양, 테스트 이름을 정한다.

## 0단계에서 받은 것

| 쓰는 것 | 모양 |
|---|---|
| 접수 | `applications.services.create_application(*, course_slug, name, email, address, contact_date, consented)`. 신청을 돌려준다. 규칙에 걸리면 `ValidationFailed`(입력란 이름은 `course`, `email`, `contact_date`, `consented`, `non_field_errors`) |
| 교육 | `Course.objects.published()`, `course.is_open_on(날짜)`, `course.curriculum_items`(순서대로) |
| 오류 응답 | `common.api.exception_handler`가 예외를 spec 7절의 모양으로 바꾼다. CSRF 실패는 `common.api.csrf_failure`가 같은 모양으로 답한다. 뷰가 따로 만들지 않는다 |
| 화면의 바탕 | `templates/base.html`(블록 `title`, `head`, `body_class`, `content`, `scripts`), `static/shared/base.css`의 변수, `static/shared/api.js`의 `api.request`, `api.fieldErrors`, `api.message` |
| 요청 수 제한의 설정 | `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["application_create"]` |

뷰 클래스와 주소의 이름은 이미 있다. 이름을 바꾸지 않고 내용만 채운다.

## 정한 것

| 번호 | 결정 | 이유 |
|---|---|---|
| A1 | 접수의 성공 응답은 201이고 본문은 `{"course": 슬러그, "contact_date": "YYYY-MM-DD"}`다. 신청 번호와 신청자의 이름, 이메일, 주소를 돌려주지 않는다 | 공개 API다. 번호는 순서대로 늘어서 접수 건수가 드러나고, 개인정보를 되돌려 줄 이유가 없다 |
| A2 | 함정 입력란의 이름은 `website`다. 값이 있으면 서비스를 부르지 않고 201과 A1의 본문으로 답한다. 저장하지 않는다 | spec은 "접수하지 않는다"까지만 정한다. 오류로 답하면 자동 제출 쪽이 함정을 알아챈다. 좁게 해석했다 |
| A3 | 함정의 판정은 뷰가 한다. 시리얼라이저는 `website`를 선택 입력란으로 받기만 한다 | 업무 규칙이 아니라 전송 단계의 걸러내기다. 서비스는 함정 입력란을 모른다 |
| A4 | 요청 수 제한은 `AnonRateThrottle`을 물려받은 클래스(`scope = "application_create"`)를 `applications/api/public.py`에 둔다. 실패한 요청도 센다 | IP 기준이다. 설정의 이름이 이미 있다 |
| A5 | 비회원 접수의 CSRF 검사는 뷰의 `dispatch`에 `csrf_protect`를 건다. 실패하면 403이고 본문은 다른 403과 같다(`forbidden`). 공통 처리(`common.api.csrf_failure`)가 한다 | DRF의 세션 인증은 로그인하지 않은 요청을 검사하지 않는다(spec 7절). 이 실패는 DRF의 예외 처리를 거치지 않으므로 설정의 `CSRF_FAILURE_VIEW`로 모양을 맞췄다 |
| A6 | 교육 조회 API의 응답 항목: 목록은 `slug`, `title`, `summary`, `image`(주소 또는 null), `application_deadline`, `is_open`. 상세는 여기에 `description`, `curriculum`(`order`, `title`, `description`의 목록)을 더한다 | 화면이 쓰는 값과 같다. 번호(id)와 공개 여부는 내보내지 않는다 |
| A7 | 페이지를 그리는 뷰는 API를 부르지 않고 `Course`의 쿼리셋을 직접 읽는다 | 서버가 그리는 화면이다(spec 6절). 같은 프로세스에서 HTTP로 돌아갈 이유가 없다 |
| A8 | 신청 폼의 날짜 입력란에 `min`을 내일로 넣는다. 검증은 서비스가 한다 | 화면의 편의다. 규칙은 한 곳(서비스)에 있다 |

## 작업

작업마다 테스트를 먼저 쓰고 실패를 본 뒤 구현한다.

### 1. 교육 조회 API

- **파일**: `courses/serializers.py`, `courses/api.py`
- **모양**
  - `CourseListSerializer`, `CourseDetailSerializer`(A6). `is_open`은 `course.is_open_on(timezone.localdate())`.
  - `CourseListAPIView.get`: `Course.objects.published()`. 페이지를 나누지 않는다. `permission_classes = [AllowAny]`.
  - `CourseDetailAPIView.get(slug)`: `published()`에서 찾는다. 없거나 공개되지 않았으면 404(`not_found`).
- **테스트**: `tests/portal/test_course_api.py`
  - `test_course01_list_api_shows_only_published`
  - `test_course01_detail_api_of_unpublished_is_404`
  - `test_course_detail_api_has_curriculum_in_order`
  - `test_course_api_marks_closed_course_as_not_open`
  - `test_course_api_is_public`(로그인 없이 200)

### 2. 공개 접수 API

- **파일**: `applications/api/serializers_public.py`, `applications/api/public.py`
- **모양**
  - `ApplicationCreateSerializer`: `course`(문자열), `name`(100자), `email`(이메일 형식), `address`(255자), `contact_date`(날짜), `consented`(불리언, 필수), `website`(선택, 빈 값 허용). 길이는 모델과 같게 둔다. 날짜가 내일 이후인지, 동의했는지, 중복인지는 보지 않는다. 서비스가 본다.
  - `ApplicationCreateThrottle(AnonRateThrottle)`(A4).
  - `ApplicationCreateAPIView.post`: `permission_classes = [AllowAny]`, `throttle_classes = [ApplicationCreateThrottle]`, CSRF 검사(A5). 시리얼라이저 검증 → `website`에 값이 있으면 A2 → `create_application(...)` → 201(A1).
- **테스트**: `tests/portal/test_application_api.py`
  - `test_app01_duplicate_email_is_400_on_email_field`
  - `test_app02_today_or_past_contact_date_is_400`
  - `test_app03_unpublished_course_is_400_on_course_field`
  - `test_app03_closed_course_is_400_as_non_field_error`
  - `test_app06_filled_trap_field_is_not_saved`(201이고 신청이 0건)
  - `test_app06_requests_over_limit_get_429`(설정을 낮춘 뒤 한도를 넘김. `Retry-After`가 있다)
  - `test_application_create_returns_201_without_personal_data`(A1)
  - `test_application_create_reserves_notice`(신청과 대기 예약이 한 건씩)
  - `test_application_create_reports_format_errors_by_field`(빈 이름, 틀린 이메일, 긴 주소, 동의 누락)
  - `test_application_create_without_csrf_token_is_403`(`Client(enforce_csrf_checks=True)`. 본문이 `code`와 `message`다)
  - `test_application_create_with_csrf_token_passes`
- **도구**: `tests/portal/conftest.py`에 요청 수 제한의 캐시를 테스트마다 비우는 자동 픽스처, 오늘을 고정하는 픽스처를 둔다.

### 3. 교육 목록 화면

- **파일**: `portal/views.py`, `templates/portal/base.html`, `templates/portal/course_list.html`, `static/portal/portal.css`
- **모양**: `CourseListPageView.get`이 `Course.objects.published()`와 오늘을 넘긴다. 카드에 대표 이미지, 제목, 한 줄 소개, 마감 여부를 보여 준다. 이미지가 없는 교육은 자리 표시를 그린다. 교육이 하나도 없으면 안내 문구를 보여 준다.
- **테스트**: `tests/portal/test_pages.py`
  - `test_course01_list_page_shows_only_published`
  - `test_course_list_page_marks_closed_course`
  - `test_course_list_page_without_courses_shows_notice`

### 4. 교육 소개 화면과 신청 폼

- **파일**: `portal/views.py`, `templates/portal/course_detail.html`, `templates/portal/_application_form.html`, `static/portal/application-form.js`, `static/portal/portal.css`
- **모양**
  - `CourseDetailPageView.get(slug)`: 공개된 교육이 아니면 404. 교육, 커리큘럼, `is_open`, 내일 날짜(A8)를 넘긴다.
  - 배치: 좁은 화면은 한 열(소개, 커리큘럼, 신청 폼의 순서). 넓은 화면은 두 열이고 신청 카드가 `position: sticky`다. 모바일을 먼저 쓰고 `min-width` 미디어 쿼리로 넓힌다.
  - 마감된 교육은 폼 대신 마감 안내를 그린다. 폼의 마크업을 내려보내지 않는다.
  - 폼: 입력란마다 `<label>`과 오류 자리(`aria-describedby`로 잇는다). 동의 체크박스 옆에 수집 항목과 이용 목적을 적는다. 보유 기간은 적지 않는다(spec 5절). 함정 입력란은 화면 밖으로 보내고 `tabindex="-1"`, `autocomplete="off"`, `aria-hidden="true"`를 준다.
  - `application-form.js`: 제출을 가로채 `api.request("POST", "/api/v1/applications/", 본문)`. 보내는 동안 버튼을 끈다. 400이면 `api.fieldErrors`의 문구를 입력란 옆에 넣고 첫 오류 입력란으로 초점을 옮긴다. 입력란 밖의 오류와 그 밖의 상태 코드는 폼 위의 알림 자리(`role="alert"`)에 `api.message`로 보여 준다. 201이면 폼 자리를 접수 완료 안내로 바꾼다.
- **테스트**: `tests/portal/test_pages.py`
  - `test_course01_detail_page_of_unpublished_is_404`
  - `test_course_detail_page_shows_title_summary_image_curriculum`
  - `test_course_detail_page_has_form_fields_and_consent_text`
  - `test_course_detail_page_of_closed_course_shows_notice_instead_of_form`
  - `test_course_detail_page_sets_csrf_cookie`(비회원이 폼을 보낼 수 있어야 한다)
  - `test_trap_field_is_hidden_from_people`(`tabindex`, `autocomplete`, `aria-hidden`)
- **화면에서 볼 것**(자동 테스트로 확인하지 못한다. 보고의 "확인하지 못함"에 적고 통합 담당이 본다): 좁은 화면과 넓은 화면의 배치, 신청 카드의 고정, 오류가 입력란 옆에 뜨는지, 성공 뒤 폼 자리가 바뀌는지.

## 다른 갈래와 만나는 곳

없다. A는 0단계의 함수만 부른다.

## 끝내는 조건

`make scope-check TRACK=a`, `make test TEST_ARGS=tests/portal`, `make check`를 통과하고 `verify-handoff`의 형식으로 보고한다. 보고의 "문서에 반영할 것"에 COURSE-01, APP-06과 APP-01~03의 API 쪽 테스트 파일을 적는다.

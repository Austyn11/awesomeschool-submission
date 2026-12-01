// 화면에서 API를 부르는 공용 함수. 데이터를 바꾸는 동작은 모두 이 함수를 거친다.
//
//   const result = await api.request("POST", "/api/v1/applications/", {name: "..."});
//   if (result.ok) { ... } else { api.fieldErrors(result.data); api.message(result.data); }
//
// 오류의 본문은 두 모양이다(docs/spec.md 7절).
//   400: {errors: {입력란: [문구]}}   입력란에 속하지 않는 오류는 non_field_errors
//   그 밖: {code, message}
(function () {
  "use strict";

  var DEFAULT_MESSAGE = "요청을 처리하지 못했습니다. 잠시 뒤 다시 시도해 주세요.";
  var NETWORK_MESSAGE = "서버에 연결하지 못했습니다. 연결을 확인하고 다시 시도해 주세요.";

  // 토큰은 요청할 때마다 쿠키에서 읽는다. 다른 탭에서 로그인하면 토큰이 바뀌는데, 페이지를
  // 그릴 때의 값을 쓰면 먼저 열어 둔 화면의 요청이 모두 거절된다. 쿠키가 없으면 페이지의 값을 쓴다.
  function csrfToken() {
    var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    if (match) return decodeURIComponent(match[1]);
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  // HTTP 오류에도 던지지 않는다. 항상 {ok, status, data}를 돌려준다.
  // 204처럼 본문이 없으면 data는 null이다. 네트워크 오류는 status가 0이다.
  async function request(method, url, body) {
    var options = {
      method: method,
      credentials: "same-origin",
      headers: { Accept: "application/json", "X-CSRFToken": csrfToken() },
    };
    if (body !== undefined && body !== null) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }

    var response;
    try {
      response = await fetch(url, options);
    } catch (error) {
      return { ok: false, status: 0, data: null };
    }

    var data = null;
    if (response.status !== 204) {
      try {
        data = await response.json();
      } catch (error) {
        data = null;
      }
    }
    return { ok: response.ok, status: response.status, data: data };
  }

  // 400 본문의 입력란별 문구. 없으면 빈 객체.
  function fieldErrors(data) {
    return data && data.errors && typeof data.errors === "object" ? data.errors : {};
  }

  // 화면에 보여 줄 문구 하나. 입력란 밖의 오류, 409 등의 message, 기본 문구의 순서로 고른다.
  function message(data, status) {
    if (status === 0) return NETWORK_MESSAGE;
    var general = fieldErrors(data).non_field_errors;
    if (general && general.length) return general[0];
    if (data && typeof data.message === "string" && data.message) return data.message;
    return DEFAULT_MESSAGE;
  }

  window.api = { request: request, fieldErrors: fieldErrors, message: message };
})();

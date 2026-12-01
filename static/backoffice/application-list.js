// 신청 목록의 동작. 데이터를 바꾸는 요청은 API로 보내고, 그 뒤에는 서버가 그린 목록 조각을
// 다시 받아 교체한다. 화면의 표시만 고치지 않는다. 필터 조건과 화면이 어긋나기 때문이다
// (docs/spec.md 6절 "변경 뒤 목록의 일관성").
(function () {
  "use strict";

  var region = document.getElementById("application-list");
  var messageBox = document.getElementById("list-message");
  if (!region || !messageBox) return;

  function showMessage(text, kind) {
    messageBox.textContent = text;
    messageBox.className = "bo-message" + (kind ? " bo-message--" + kind : "");
    messageBox.hidden = false;
  }

  // 400이면 그 입력란의 문구를, 아니면 응답의 문구를 고른다.
  function errorText(result, field) {
    var messages = window.api.fieldErrors(result.data)[field];
    if (Array.isArray(messages) && messages.length) return messages[0];
    return window.api.message(result.data, result.status);
  }

  // 서버가 페이지를 맞췄으면(지금 페이지가 비어 마지막 페이지로 감) 주소도 따라간다.
  function syncPageInAddress() {
    var fragment = region.querySelector("[data-list-fragment]");
    if (!fragment) return;
    var url = new URL(window.location.href);
    if (url.searchParams.has("page") && url.searchParams.get("page") !== fragment.dataset.page) {
      url.searchParams.set("page", fragment.dataset.page);
      window.history.replaceState(null, "", url);
    }
  }

  // 목록 영역을 지금의 주소(필터, 정렬, 페이지)로 다시 받아 교체한다.
  // 실패하면 화면의 기존 값을 그대로 두고 false를 돌려준다.
  async function reloadList() {
    var response;
    try {
      response = await fetch(window.location.pathname + window.location.search, {
        headers: { "X-Partial": "list" },
        credentials: "same-origin",
        cache: "no-store",
      });
    } catch (error) {
      return false;
    }
    if (response.redirected) {
      // 로그인이 풀렸다. 조각 자리에 로그인 화면을 끼우지 않고 페이지를 다시 연다.
      window.location.reload();
      return true;
    }
    if (!response.ok && response.status !== 400) return false;
    region.innerHTML = await response.text();
    syncPageInAddress();
    return true;
  }

  async function reloadListOrWarn(doneText) {
    if (await reloadList()) {
      showMessage(doneText, "success");
    } else {
      showMessage(doneText + " 목록을 다시 불러오지 못했습니다. 페이지를 새로 고쳐 주세요.", "error");
    }
  }

  async function changeStatus(select) {
    var previous = select.dataset.current;
    select.disabled = true;
    var result = await window.api.request("PATCH", select.dataset.url, { status: select.value });
    if (!result.ok) {
      // 실패하면 이전 값으로 되돌리고 오류를 보여 준다.
      select.value = previous;
      select.disabled = false;
      showMessage(errorText(result, "status"), "error");
      return;
    }
    await reloadListOrWarn("상태를 바꿨습니다.");
  }

  async function requestNotices(button) {
    var ids = Array.prototype.map.call(
      region.querySelectorAll("[data-select-row]:checked"),
      function (box) {
        return Number(box.value);
      }
    );
    if (!ids.length) {
      showMessage("안내를 보낼 신청을 골라 주세요.", "error");
      return;
    }
    button.disabled = true;
    var result = await window.api.request("POST", region.dataset.bulkUrl, { application_ids: ids });
    if (!result.ok) {
      button.disabled = false;
      showMessage(errorText(result, "application_ids"), "error");
      return;
    }
    var text = result.data.requested + "건의 안내를 요청했습니다.";
    if (result.data.skipped) {
      text +=
        " " + result.data.skipped + "건은 건너뛰었습니다(미발송이나 실패가 아닌 신청, 지워진 신청).";
    }
    await reloadListOrWarn(text);
  }

  // 정렬은 고르는 즉시 목록만 다시 그린다. 주소도 함께 바꿔, 새로 고치거나 상세에서
  // 돌아와도 같은 순서가 보인다. 순서가 바뀌면 지금 페이지의 뜻이 없으므로 첫 페이지로 간다.
  var orderingSelect = document.querySelector("[data-ordering-select]");
  var defaultOrdering = orderingSelect ? orderingSelect.options[0].value : "";

  async function changeOrdering() {
    var url = new URL(window.location.href);
    url.searchParams.set("ordering", orderingSelect.value);
    url.searchParams.delete("page");
    window.history.pushState(null, "", url);
    orderingSelect.disabled = true;
    var done = await reloadList();
    orderingSelect.disabled = false;
    // 조각을 받지 못하면 페이지를 통째로 다시 연다. 주소는 이미 새 정렬이다.
    if (!done) window.location.reload();
  }

  if (orderingSelect) {
    orderingSelect.addEventListener("change", changeOrdering);
    // 뒤로 가기와 앞으로 가기. 주소의 정렬을 선택 상자에 되돌리고 목록을 다시 받는다.
    window.addEventListener("popstate", async function () {
      var ordering = new URL(window.location.href).searchParams.get("ordering") || defaultOrdering;
      orderingSelect.value = ordering;
      if (!(await reloadList())) window.location.reload();
    });
  }

  // 조각을 교체해도 이어지도록 목록 영역에 한 번만 건다.
  region.addEventListener("change", function (event) {
    var target = event.target;
    if (target.matches("[data-status-select]")) {
      changeStatus(target);
    } else if (target.matches("[data-select-all]")) {
      region.querySelectorAll("[data-select-row]").forEach(function (box) {
        box.checked = target.checked;
      });
    }
  });

  region.addEventListener("click", function (event) {
    var button = event.target.closest("[data-bulk-notice]");
    if (button && !button.disabled) requestNotices(button);
  });
})();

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

  function hideMessage() {
    messageBox.hidden = true;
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

  // 정렬은 표의 머리글에 있는 ▲▼ 링크다. 누르면 페이지를 다시 열지 않고 목록만 다시
  // 그린다. 주소도 함께 바꿔, 새로 고치거나 상세에서 돌아와도 같은 순서가 보인다.
  var orderingField = document.querySelector("[data-ordering-field]");

  // "조회"를 눌렀을 때 지금의 정렬이 함께 가도록 필터 폼의 숨은 값을 주소와 맞춘다.
  function syncOrderingField() {
    if (!orderingField) return;
    orderingField.value = new URL(window.location.href).searchParams.get("ordering") || "";
  }

  async function changeOrdering(link) {
    window.history.pushState(null, "", link.href);
    syncOrderingField();
    // 조각을 받지 못하면 페이지를 통째로 다시 연다. 주소는 이미 새 정렬이다.
    if (!(await reloadList())) window.location.reload();
  }

  // 뒤로 가기와 앞으로 가기. 주소의 정렬로 목록을 다시 받는다.
  window.addEventListener("popstate", async function () {
    syncOrderingField();
    if (!(await reloadList())) window.location.reload();
  });

  // 조각을 교체해도 이어지도록 목록 영역에 한 번만 건다.
  // 상태 선택 상자는 고르는 즉시 저장한다. 다만 Windows와 Linux의 브라우저는 닫힌 선택
  // 상자에서 화살표나 글자 키를 누를 때마다 값을 바꾸므로, 키보드로 지나가는 값이 모두
  // 저장되고 이력에 남는다. 키를 누른 직후에 바뀐 값은 저장을 미루고, Enter를 누르거나
  // 초점이 떠날 때 저장한다. Esc는 원래 값으로 되돌린다.
  var KEYBOARD_CHANGE_MS = 150;
  var lastKeyAt = 0;
  // 펼친 목록에서 Enter나 띄어쓰기로 고른 값은 고른 것이므로 바로 저장한다.
  var lastCommitKeyAt = 0;

  function settleStatus(select) {
    if (!select.dataset.pending) return;
    delete select.dataset.pending;
    if (select.value !== select.dataset.current) changeStatus(select);
  }

  region.addEventListener("keydown", function (event) {
    var select = event.target;
    if (!select.matches || !select.matches("[data-status-select]")) return;
    if (event.key === "Enter" || event.key === " ") {
      lastCommitKeyAt = Date.now();
      if (event.key === "Enter" && select.dataset.pending) {
        event.preventDefault();
        settleStatus(select);
      }
      return;
    }
    if (event.key === "Escape") {
      if (select.dataset.pending) {
        delete select.dataset.pending;
        select.value = select.dataset.current;
        hideMessage();
      }
      return;
    }
    lastKeyAt = Date.now();
  });

  region.addEventListener("focusout", function (event) {
    if (event.target.matches && event.target.matches("[data-status-select]")) {
      settleStatus(event.target);
    }
  });

  region.addEventListener("change", function (event) {
    var select = event.target;
    if (!select.matches("[data-status-select]")) return;
    var now = Date.now();
    if (now - lastKeyAt < KEYBOARD_CHANGE_MS && now - lastCommitKeyAt >= KEYBOARD_CHANGE_MS) {
      select.dataset.pending = "1";
      showMessage("Enter를 누르거나 다른 곳으로 옮기면 상태를 저장합니다. Esc는 되돌립니다.", "info");
      return;
    }
    delete select.dataset.pending;
    changeStatus(select);
  });

  region.addEventListener("click", function (event) {
    // 새 탭으로 여는 등의 누름은 브라우저에 맡긴다.
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    var sort = event.target.closest("a[data-sort]");
    if (sort) {
      event.preventDefault();
      changeOrdering(sort);
      return;
    }
    // 줄의 어디를 눌러도 그 신청의 상세로 간다. 줄 안의 링크와 상태 선택 상자는 제 일을
    // 하게 두고, 글자를 끌어서 고르는 중이면 넘어가지 않는다.
    var row = event.target.closest("tr[data-row-link]");
    if (!row || event.target.closest("a, select, button, input, label, [data-no-row-link]")) return;
    if (String(window.getSelection())) return;
    var target = row.querySelector("a[data-row-target]");
    if (target) window.location.assign(target.href);
  });
})();

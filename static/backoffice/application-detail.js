// 신청 상세의 동작. 저장, 안내 보내기, 삭제는 API를 부른다.
// 성공하면 페이지를 다시 불러온다. 이력과 안내의 값이 서버의 것과 같아야 하기 때문이다.
// 실패하면 입력값을 그대로 두고 오류를 보여 준다(docs/spec.md 6절).
(function () {
  "use strict";

  var root = document.getElementById("application-detail");
  var form = document.getElementById("edit-form");
  var messageBox = document.getElementById("detail-message");
  var deleteDialog = document.getElementById("delete-dialog");
  var resendDialog = document.getElementById("resend-dialog");
  var sendDialog = document.getElementById("send-dialog");
  if (!root || !form || !messageBox || !deleteDialog || !resendDialog) return;

  var FIELDS = ["name", "email", "address", "contact_date", "status", "note"];
  var buttons = document.querySelectorAll(
    "[data-save], [data-notice-send], [data-delete-open], [data-delete-confirm], [data-resend-confirm]"
  );

  function showMessage(text, kind) {
    messageBox.textContent = text;
    messageBox.className = "bo-message" + (kind ? " bo-message--" + kind : "");
    messageBox.hidden = false;
  }

  function setBusy(busy) {
    buttons.forEach(function (button) {
      button.disabled = busy;
    });
  }

  function clearErrors() {
    messageBox.hidden = true;
    form.querySelectorAll("[data-error-for]").forEach(function (slot) {
      slot.textContent = "";
      slot.hidden = true;
    });
    form.querySelectorAll("[aria-invalid]").forEach(function (input) {
      input.removeAttribute("aria-invalid");
    });
  }

  // 입력란 옆에 그 입력란의 문구를 보여 준다. 자리가 없는 이름의 문구는 위쪽에 모은다.
  function showErrors(result) {
    var errors = window.api.fieldErrors(result.data);
    var rest = [];
    Object.keys(errors).forEach(function (name) {
      var messages = Array.isArray(errors[name]) ? errors[name] : [String(errors[name])];
      var slot = form.querySelector('[data-error-for="' + name + '"]');
      if (!slot) {
        rest = rest.concat(messages);
        return;
      }
      slot.textContent = messages.join(" ");
      slot.hidden = false;
      var input = form.elements[name];
      if (input) input.setAttribute("aria-invalid", "true");
    });
    if (rest.length) {
      showMessage(rest.join(" "), "error");
    } else if (!Object.keys(errors).length) {
      showMessage(window.api.message(result.data, result.status), "error");
    } else {
      showMessage("저장하지 못했습니다. 표시된 항목을 확인해 주세요.", "error");
    }
  }

  // 서버가 그린 값. 브라우저가 새로 고침 뒤 입력값을 되살려도 이 값은 서버의 것이다.
  function loadedValue(input) {
    if (input.tagName === "SELECT") {
      var chosen = Array.prototype.find.call(input.options, function (option) {
        return option.defaultSelected;
      });
      return chosen ? chosen.value : input.options[0].value;
    }
    return input.defaultValue;
  }

  // 화면을 열었을 때와 달라진 항목만 모은다. 고치지 않은 항목을 보내면, 그 사이 다른
  // 담당자가 바꾼 값(상태 등)을 옛 값으로 되돌리게 된다.
  function changedFields() {
    var body = {};
    FIELDS.forEach(function (name) {
      var input = form.elements[name];
      if (input.value !== loadedValue(input)) body[name] = input.value;
    });
    // 메모는 상태를 바꿀 때의 이력에만 남는다. 상태가 그대로면 보내지 않는다.
    if (!("status" in body)) delete body.note;
    return body;
  }

  async function save() {
    clearErrors();
    var body = changedFields();
    if (!Object.keys(body).length) {
      showMessage("바뀐 내용이 없습니다.", "");
      return;
    }
    setBusy(true);
    var result = await window.api.request("PATCH", root.dataset.url, body);
    if (result.ok) {
      window.location.reload();
      return;
    }
    setBusy(false);
    showErrors(result);
  }

  async function sendNotice(confirmResend) {
    clearErrors();
    setBusy(true);
    var result = await window.api.request("POST", root.dataset.noticeUrl, {
      confirm_resend: confirmResend,
    });
    if (result.ok) {
      window.location.reload();
      return;
    }
    setBusy(false);
    if (result.status === 409 && result.data && result.data.code === "notice_already_sent") {
      // 이미 보낸 신청이다. 확인을 받은 뒤에만 다시 요청한다.
      resendDialog.showModal();
      return;
    }
    showMessage(window.api.message(result.data, result.status), "error");
  }

  async function remove() {
    setBusy(true);
    var result = await window.api.request("DELETE", root.dataset.url);
    if (result.ok) {
      // 들어올 때의 목록(필터와 페이지)으로 돌아간다. 페이지가 비었으면 서버가 맞춘다.
      window.location.assign(root.dataset.listUrl);
      return;
    }
    setBusy(false);
    deleteDialog.close();
    showMessage(window.api.message(result.data, result.status), "error");
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    save();
  });

  // 발송 버튼은 바로 보내지 않는다. 확인 창을 열고, 확인을 눌러야 요청한다.
  document.querySelector("[data-notice-send]").addEventListener("click", function () {
    clearErrors();
    sendDialog.showModal();
  });

  document.querySelector("[data-send-confirm]").addEventListener("click", function () {
    sendDialog.close();
    sendNotice(false);
  });

  document.querySelector("[data-resend-confirm]").addEventListener("click", function () {
    resendDialog.close();
    sendNotice(true);
  });

  document.querySelector("[data-delete-open]").addEventListener("click", function () {
    clearErrors();
    deleteDialog.showModal();
  });

  document.querySelector("[data-delete-confirm]").addEventListener("click", remove);

  document.querySelectorAll("[data-dialog-cancel]").forEach(function (button) {
    button.addEventListener("click", function () {
      button.closest("dialog").close();
    });
  });
})();

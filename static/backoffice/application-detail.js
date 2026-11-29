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

  async function save() {
    clearErrors();
    var body = {};
    FIELDS.forEach(function (name) {
      body[name] = form.elements[name].value;
    });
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

  document.querySelector("[data-notice-send]").addEventListener("click", function () {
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
